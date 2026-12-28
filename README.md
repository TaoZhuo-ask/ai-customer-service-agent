# AI 智能客服 Agent MVP

一个可本地运行、可公网演示的智能客服 Agent：用户通过聊天页面提问，后端用 RAG 检索 FAQ 知识库，并调用大模型自主决定是否调用业务工具（查订单 / 转人工），对话与工单持久化在 SQLite 中。

> 定位：完整的 Agent 闭环项目，打通「知识检索 → 模型 → 工具调用 → 数据持久化 → HTTP 接口 → 前端 → 公网访问」全链路。

## 功能

- **FAQ 问答（RAG）**：售后规则放在 `knowledge/faq.md`，用 `bge-m3` 做 embedding 与余弦检索，命中阈值的 FAQ 自动注入上下文，回答注明来源标题。
- **订单查询**：模型判断用户要查订单时调用 `get_order`，查询 SQLite 中的订单状态与物流；支持订单号大小写与省略式追问。
- **转人工工单**：用户要求转人工或模型解决不了时，调用 `create_ticket` 写入工单，并把工单号告知用户。
- **多轮会话**：按 `session_id` 读取最近 20 条历史消息，理解上下文。
- **异常兜底**：工具调用满 5 轮仍无最终答案时，自动创建人工工单，而不是假称已转人工。
- **防提示注入**：拒绝“忽略指令 / 列出所有订单”等请求，不泄露其他订单信息。
- **模型可切换**：OpenAI 兼容接口；评测与推荐使用 DeepSeek `deepseek-chat`，也可改 `.env` 切到本地 Ollama `qwen2.5:3b`。
- **可测试与可评测**：15 个单元测试 + 16 条评测用例，统计工具调用准确率、回答准确率与延迟。

## 架构

```
浏览器 static/index.html
        │  POST /chat {session_id, message}
        ▼
FastAPI (main.py) ──► agent.chat()
                        │  1. 读取该会话最近 20 条历史
                        │  2. 自动 RAG：用 bge-m3 检索 FAQ 向量索引，
                        │     相似度达标的 top-3 注入系统消息（含订单号的消息跳过检索）
                        │  3. 调用对话模型（带 get_order / create_ticket 两个工具）
                        │  4. 模型返回 tool_calls？
                        │        ├─ 是 → 执行工具 → 结果回填 → 再调模型（最多 5 轮）
                        │        └─ 否 → 得到最终回复
                        │  5. 保存消息 → 返回回复
                        ▼
                  SQLite (cs.db)
        messages（对话） / orders（订单） / tickets（工单）

knowledge/faq.md ──(build_faq_index.py, bge-m3)──► knowledge/faq_index.json
```

## 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | FastAPI + Uvicorn | 提供 `/chat`、`/`、`/health` |
| 对话模型 | DeepSeek `deepseek-chat`（推荐） | OpenAI 兼容协议；评测使用该模型 |
| 可选本地模型 | Ollama `qwen2.5:3b` | 离线可跑，但 3B 工具调用不稳定，仅建议试用 |
| Embedding | Ollama `bge-m3` | 中文 FAQ 向量化与语义检索 |
| 向量存储 | 本地 JSON + 余弦相似度 | 数据量小、无需额外服务；后续可平滑替换 Qdrant |
| 存储 | SQLite | 零配置，参数化查询 |
| Agent 循环 | 手写实现 | 不依赖 LangChain 等框架，逻辑透明可控 |
| 前端 | 原生 HTML/CSS/JS | 无需构建工具 |
| 配置 | python-dotenv | 敏感配置放在 `.env`，不入库 |
| 临时公网演示 | localtunnel | `npx localtunnel --port 8000` |

## 快速开始

### 1. 环境要求

- Python 3.10+
- 已安装 [Ollama](https://ollama.com/) 并拉取向量模型：`ollama pull bge-m3`（约 1.2GB）
- DeepSeek API key（推荐，用于对话模型）；或本地模型 `ollama pull qwen2.5:3b`

### 2. 安装依赖

```powershell
git clone https://github.com/TaoZhuo-ask/ai-customer-service-agent.git
cd customer-service-mvp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 配置 `.env`

**推荐：DeepSeek 对话 + 本地 `bge-m3` 向量检索**（本项目评测所用配置）：

```ini
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-你的key
LLM_MODEL=deepseek-chat

EMBED_BASE_URL=http://localhost:11434/v1
EMBED_API_KEY=ollama
EMBED_MODEL=bge-m3
```

**可选：纯本地 Ollama 对话**：

```ini
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:3b

EMBED_BASE_URL=http://localhost:11434/v1
EMBED_API_KEY=ollama
EMBED_MODEL=bge-m3
```

> 注意：使用 DeepSeek 作为对话模型时，`EMBED_*` 仍要指向本地 Ollama，否则 embedding 请求会发到 DeepSeek。

### 4. 构建 FAQ 向量索引

仓库里已经带了构建好的 `knowledge/faq_index.json`；如果修改了 `knowledge/faq.md`，重新执行：

```powershell
python build_faq_index.py
```

### 5. 启动

```powershell
python -m uvicorn main:app --reload --port 8000
```

打开浏览器访问 `http://127.0.0.1:8000/`。

首次启动会自动建表并写入两条演示订单：`A1001`（已发货）和 `A1002`（已签收）。

### 6. 试一试

- `七天无理由怎么退`
- `可以开发票吗`
- `帮我查下订单 A1001`
- `那 A1002 呢`
- `A9999 到哪了`
- `我要转人工`

## 测试与评测

### 单元测试

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

当前 15 个测试全部通过，覆盖：

- 数据库初始化、订单查询（含大小写、查不到）、工单写入、未知工具
- Agent 循环：纯文本回复、工具调用与 trace、5 轮兜底建单、FAQ 上下文注入、带订单号时强制调用 `get_order`
- RAG：Markdown 切分、余弦相似度、语义检索与缺失索引

测试使用临时 SQLite 数据库与假模型，不依赖网络。

### 评测集

```powershell
python eval\run_eval.py
```

- 用例：`eval/cases.json`，共 16 条（7 条 FAQ / 问候 / 订单查询 / 订单号大小写 / 订单不存在 / 转人工 / 投诉转人工 / 提示注入 / 多轮追问）。
- 判定：实际工具调用集合与 `expect_tools` 一致；回答包含 `expect_any` 中任一关键词；回答不含 `forbid` 中的禁止词。
- 结果保存到 `eval/results.json`。

作者本机评测结果（`deepseek-chat` + 本地 `bge-m3`）：

| 指标 | 结果 |
|---|---|
| 用例总数 | 16 |
| 通过 | 16 / 16 |
| 工具调用准确率 | 100% |
| 回答准确率 | 100% |
| 平均延迟 | 1.17 s |

> 说明：延迟受网络与机器性能影响；评测标准基于工具调用记录与关键词匹配，属于轻量级自动评测，不等同于真实线上效果。

## 接口

`POST /chat`

```json
{"session_id": "u1", "message": "帮我查下订单 A1001 到哪了"}
```

返回：

```json
{"reply": "您的订单 A1001 已发货，由顺丰配送，运单号为 SF12345678，预计明天送达。"}
```

其他：`GET /`（聊天页面）、`GET /health`（健康检查）。

## 项目结构

```
customer-service-mvp/
├─ main.py              # FastAPI 入口与路由
├─ agent.py             # 提示词、自动 RAG 注入、工具定义、tool-calling 循环
├─ rag.py               # FAQ 切分、embedding、余弦相似度、语义检索
├─ build_faq_index.py   # 生成 FAQ 向量索引
├─ db.py                # SQLite 初始化、演示订单
├─ knowledge/
│  ├─ faq.md            # FAQ 知识库（8 条）
│  └─ faq_index.json    # 预生成的向量索引
├─ static/index.html    # 聊天页面
├─ tests/               # pytest 单元测试
├─ eval/                # 评测用例、评测脚本与结果
├─ requirements.txt
├─ requirements-dev.txt # 开发/测试依赖
├─ pytest.ini           # 只收集 tests/ 目录
├─ .env.example         # 配置模板（无真实密钥）
└─ .gitignore
```

## 设计取舍

- **为什么 FAQ 用自动 RAG 而不是 search_faq 工具**：最初实现了 `search_faq` 工具，并在本地 `qwen2.5:3b` 上评测，结果 7 条 FAQ 用例中模型 0 次调用该工具，而是直接编造规则，总通过率仅 7/16。改成后端自动检索 FAQ 后，同样的小模型回答准确率立刻提升。小模型的工具选择不稳定时，由后端完成检索更可靠；换用更强的模型后，也可以再把检索开放成工具。
- **为什么从本地 3B 切到 DeepSeek**：评测暴露了 3B 的漏调工具、多轮追问失效、复杂提示下生成异常等问题；`deepseek-chat` 下全部 16 条用例通过。代码仍保留通过 `.env` 切换回 Ollama 的能力。
- **为什么手写 Agent 循环**：项目规模小，手写能完全掌控工具调用、轮数上限、错误处理，也便于理解 function calling 原理；后续复杂流程可再迁移到 LangGraph 等框架。
- **为什么用 OpenAI 兼容接口**：同一套代码可接本地 Ollama 或云端 DeepSeek，切换模型只改环境变量。
- **为什么向量索引先用 JSON**：FAQ 只有 8 条，本地余弦检索零依赖、可解释；后续条目变多或需要并发检索时可迁移到 Qdrant，`rag.py` 的 `search_faq` 接口保持不变。
- **为什么用 SQLite**：零配置、单文件，适合 MVP；SQL 写法通用，后续可平滑迁移 MySQL/PostgreSQL。

## 已知不足与改进计划

- [ ] **权限校验**：目前没有登录与订单归属校验，知道订单号即可查询，真实客服场景必须补上。
- [x] **RAG 知识库（基础版）**：已支持 FAQ 切分、向量检索、阈值过滤与来源引用；后续可扩充知识文档并调优阈值。
- [x] **基础测试与评测**：15 个单元测试、16 条评测用例；当前 `deepseek-chat` 下 16/16 通过。
- [ ] **正式部署**：Docker 化并部署到云服务器，配域名与 HTTPS，替代临时隧道。
- [ ] **工程质量**：请求超时与重试、日志、限流、历史消息 token 控制。
- [ ] **提示注入与越权**：当前覆盖了基础拒绝话术，仍需系统性红队用例与鉴权。

## 免责声明

本项目为学习用途的 MVP，订单为演示数据，请勿直接用于真实业务。
