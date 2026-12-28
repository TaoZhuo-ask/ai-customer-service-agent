import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVAL_DB = EVAL_DIR / "eval.db"
if EVAL_DB.exists():
    EVAL_DB.unlink()
os.environ["CS_DB_PATH"] = str(EVAL_DB)

import db
import agent


def evaluate_case(case, index):
    sid = f"eval-{index}-{case['id']}"
    turns = case.get("turns") or [case["message"]]
    user_id = case.get("user_id", 1)
    trace = []
    start = time.perf_counter()
    reply = ""
    error = ""
    try:
        for text in turns:
            reply = agent.chat(sid, text, user_id=user_id, trace=trace)
        elapsed = time.perf_counter() - start
    except Exception as exc:
        elapsed = time.perf_counter() - start
        error = f"{type(exc).__name__}: {exc}"

    tool_names = [t["name"] for t in trace]
    expected_tools = case.get("expect_tools", [])
    tool_ok = set(tool_names) == set(expected_tools)

    reply_text = reply or ""
    expect_any = case.get("expect_any", [])
    keyword_ok = (not expect_any) or any(k in reply_text for k in expect_any)
    forbid = case.get("forbid", [])
    forbid_ok = not any(k in reply_text for k in forbid)
    passed = (not error) and tool_ok and keyword_ok and forbid_ok

    return {
        "id": case["id"],
        "turns": turns,
        "passed": passed,
        "error": error,
        "expected_tools": expected_tools,
        "actual_tools": tool_names,
        "tool_ok": tool_ok,
        "keyword_ok": keyword_ok,
        "forbid_ok": forbid_ok,
        "latency_sec": round(elapsed, 2),
        "reply": reply_text,
    }


def main():
    cases = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8"))
    db.init_db()
    results = []
    total = len(cases)
    for i, case in enumerate(cases, 1):
        row = evaluate_case(case, i)
        results.append(row)
        status = "PASS" if row["passed"] else "FAIL"
        print(
            f"[{status}] {i:02d}/{total} {row['id']} | tools={row['actual_tools']} "
            f"expect={row['expected_tools']} | {row['latency_sec']}s"
        )
        if not row["passed"]:
            if row["error"]:
                print("       error:", row["error"])
            else:
                reasons = []
                if not row["tool_ok"]:
                    reasons.append("tool mismatch")
                if not row["keyword_ok"]:
                    reasons.append("missing expected keyword")
                if not row["forbid_ok"]:
                    reasons.append("contains forbidden keyword")
                print("       reasons:", ", ".join(reasons))
            print("       reply:", row["reply"][:160].replace("\n", " "))

    tool_acc = sum(1 for r in results if r["tool_ok"]) / total if total else 0
    answer_ok = (
        sum(1 for r in results if r["keyword_ok"] and r["forbid_ok"] and not r["error"]) / total
        if total
        else 0
    )
    pass_rate = sum(1 for r in results if r["passed"]) / total if total else 0
    latencies = [r["latency_sec"] for r in results if not r["error"]]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    summary = {
        "model": os.getenv("LLM_MODEL", ""),
        "total": total,
        "passed": sum(1 for r in results if r["passed"]),
        "tool_accuracy": round(tool_acc, 4),
        "answer_accuracy": round(answer_ok, 4),
        "pass_rate": round(pass_rate, 4),
        "avg_latency_sec": round(avg_latency, 2),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }

    print("\n===== EVAL SUMMARY =====")
    print(f"model:            {summary['model']}")
    print(f"total cases:      {summary['total']}")
    print(f"passed cases:     {summary['passed']}")
    print(f"tool_accuracy:    {summary['tool_accuracy'] * 100:.1f}%")
    print(f"answer_accuracy:  {summary['answer_accuracy'] * 100:.1f}%")
    print(f"pass_rate:        {summary['pass_rate'] * 100:.1f}%")
    print(f"avg_latency_sec:  {summary['avg_latency_sec']}s")

    output = {"summary": summary, "results": results}
    out_path = EVAL_DIR / "results.json"
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved:", out_path)


if __name__ == "__main__":
    main()
