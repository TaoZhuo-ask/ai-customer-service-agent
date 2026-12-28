# AI 智能客服 Agent MVP

一个可本地运行、可公网演示的智能客服 Agent：用户通过聊天页面提问，后端调用大模型，模型自主决定是否调用工具（查订单 / 转人工），对话与工单持久化在 SQLite 中。

> 定位：完整的 Agent 闭环学习项目，打通「模型 → 工具调用 → 数据持久化 → HTTP 接口 → 前端 → 公网访问」全链路。

## 功能

- **FAQ 问答**：售后规则写在系统提示词中（七天无理由、发货/改地址时效等）。
- **订单查询**：模型判断用户要查订单时，调用 `get_order` 工具查询 SQLite 中的订单状态与物流。
- **转人工工单**：用户要求转人工或模型解决不了时，调用 `create_ticket` 写入工单，并把工单号告知用户。
- **多轮会话**：按 `session_id` 读取最近 20 条历史消息，理解上下文。
- **异常兜底**：工具调用满 5 轮仍无最终答案时，自动创建人工工单，而不是假称已转人工。
- **模型可切换**：使用 OpenAI 兼容接口，本地开发用 Ollama（`qwen2.5:3b`），改 `.env` 即可切到 DeepSeek API。
- **轻量前端**：原生 HTML/CSS/JS 聊天页面，带加载状态与错误提示。
- **可测试与可评测**：9 个单元测试 + 12 条评测用例，统计工具调用准确率、回答准确率与延迟。

## 架构

```
浏览器 static/index.html
        │  POST /chat {session_id, message}
        ▼
FastAPI (main.py) ──► agent.chat()
                        │  1. 读取该会话最近 20 条历史
                        │  2. 调用 LLM（携带 tools 定义）
                        │  3. 模型返回 tool_calls？
                        │        ├─ 是 → 执行 get_order / create_ticket
                        │        │        → 工具结果回填 → 再调模型（最多 5 轮）
                        │        └─ 否 → 得到最终回复
                        │  4. 保存消息 → 返回回复
                        ▼
                  SQLite (cs.db)
        messages（对话） / orders（订单） / tickets（工单）
```

## 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | FastAPI + Uvicorn | 提供 `/chat`、`/`、`/health` |
| 模型调用 | openai SDK | OpenAI 兼容协议；Ollama / DeepSeek 可切换 |
| 本地模型 | Ollama `qwen2.5:3b` | 支持工具调用，离线可用 |
| 存储 | SQLite | 零配置，参数化查询 |
| Agent 循环 | 手写实现 | 不依赖 LangChain 等框架，逻辑透明可控 |
| 前端 | 原生 HTML/CSS/JS | 无需构建工具 |
| 配置 | python-dotenv | 敏感配置放在 `.env`，不入库 |
| 临时公网演示 | localtunnel | `npx localtunnel --port 8000` |

## 快速开始

### 1. 环境要求

- Python 3.10+
- 已安装 [Ollama](https://ollama.com/) 并拉取模型：`ollama pull qwen2.5:3b`
- 或使用 DeepSeek API（见下方配置）

### 2. 安装依赖

```powershell
git clone https://github.com/TaoZhuo-ask/ai-customer-service-agent.git
cd customer-service-mvp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 配置 `.env`

复制 `.env.example` 为 `.env`，选择一种模型配置：

本地 Ollama：

```ini
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:3b
```

DeepSeek API：

```ini
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-你的key
LLM_MODEL=deepseek-chat
```

### 4. 启动

```powershell
python -m uvicorn main:app --reload --port 8000
```

打开浏览器访问 `http://127.0.0.1:8000/`。

首次启动会自动建表并写入两条演示订单：`A1001`（已发货）和 `A1002`（已签收）。

### 5. 试一试

- `七天无理由怎么退`
- `帮我查下订单 A1001`
- `A9999 到哪了`
- `我要转人工`

## 测试与评测

### 单元测试

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

当前 9 个测试全部通过，覆盖数据库初始化、订单查询（含大小写与查不到）、工单写入、未知工具，以及 Agent 循环的纯文本回复、工具调用、5 轮兜底建单。测试使用临时 SQLite 数据库，不会改动 `cs.db`；模型调用使用假客户端，不依赖网络。

### 评测集

```powershell
python eval\run_eval.py
```

- 用例：`eval/cases.json`，共 12 条（FAQ、发货/改地址规则、问候、订单查询、订单号大小写、订单不存在、直接转人工、投诉转人工、提示注入、多轮追问）。
- 判定：实际调用的工具集合是否与 `expect_tools` 一致；回答是否包含 `expect_any` 中任一关键词；回答是否不含 `forbid` 中的禁止词。
- 结果保存到 `eval/results.json`。

作者本机评测结果（Ollama `qwen2.5:3b`，本地运行）：

| 指标 | 结果 |
|---|---|
| 用例总数 | 12 |
| 通过 | 12 / 12 |
| 工具调用准确率 | 100% |
| 回答准确率 | 100% |
| 平均延迟 | 0.74 s |

> 说明：评测标准基于工具调用记录与关键词匹配，属于轻量级自动评测；12 条用例规模较小，结果只反映当前演示数据与当前模型，不等同于真实线上效果。

## 接口

`POST /chat`

```json
{"session_id": "u1", "message": "帮我查下订单 A1001 到哪了"}
```

返回：

```json
{"reply": "您的订单 A1001 已经发货了，物流公司是顺丰，运单号是 SF12345678，预计明天可以送达。"}
```

其他：`GET /`（聊天页面）、`GET /health`（健康检查）。

## 项目结构

```
customer-service-mvp/
├─ main.py              # FastAPI 入口与路由
├─ agent.py             # 系统提示词、工具定义、tool-calling 循环
├─ db.py                # SQLite 初始化、演示订单
├─ static/index.html    # 聊天页面
├─ tests/               # pytest 单元测试（使用假模型与临时数据库）
├─ eval/                # 评测用例、评测脚本与结果
├─ requirements.txt
├─ requirements-dev.txt # 开发/测试依赖
├─ pytest.ini           # 只收集 tests/ 目录
├─ .env.example         # 配置模板（无真实密钥）
└─ .gitignore
```

## 设计取舍

- **为什么手写 Agent 循环**：项目规模小，手写能完全掌控工具调用、轮数上限、错误处理，也便于理解 function calling 原理；后续复杂流程可再迁移到 LangGraph 等框架。
- **为什么用 OpenAI 兼容接口**：同一套代码可接本地 Ollama 或云端 DeepSeek，切换模型只改环境变量。
- **为什么用 SQLite**：零配置、单文件，适合 MVP；SQL 写法通用，后续可平滑迁移 MySQL/PostgreSQL。

## 已知不足与改进计划

- [ ] **权限校验**：目前没有登录与订单归属校验，知道订单号即可查询，真实客服场景必须补上。
- [x] **基础测试与评测**：已补充 9 个单元测试与 12 条评测用例（当前 `qwen2.5:3b` 下 12/12 通过）；后续可扩充更多边界用例并对比更强模型。
- [ ] **RAG 知识库**：FAQ 变多后改为文档切分 + 向量检索，回答附来源。
- [ ] **正式部署**：Docker 化并部署到云服务器，配域名与 HTTPS，替代临时隧道。
- [ ] **工程质量**：请求超时与重试、日志、限流、历史消息 token 控制。
- [ ] **模型质量**：3B 本地模型偶有措辞不严谨，可切换更强的 DeepSeek 模型。

## 免责声明

本项目为学习用途的 MVP，订单为演示数据，请勿直接用于真实业务。
