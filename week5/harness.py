"""Week 5 trace-enabled Groq Agent Loop with tool guardrails."""

import copy
import json
import os
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
WEEK4_DIR = REPO_ROOT / "week4"
if str(WEEK4_DIR) not in sys.path:
    sys.path.insert(0, str(WEEK4_DIR))

from week4_multi_tools import MODEL as WEEK4_MODEL, TOOL_SCHEMAS as WEEK4_TOOL_SCHEMAS  # noqa: E402
from week5_guard import guarded, record  # noqa: E402

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", os.getenv("MODEL", WEEK4_MODEL))
MAX_STEPS = int(os.getenv("MAX_STEPS", "6"))
TIMEOUT = float(os.getenv("TIMEOUT", "60"))
if MAX_STEPS < 1 or TIMEOUT <= 0:
    raise ValueError("MAX_STEPS and TIMEOUT must be positive")

# Copy the Week 4 schemas, then tighten their descriptions for this week's guards.
TOOL_SCHEMAS = copy.deepcopy(WEEK4_TOOL_SCHEMAS)
for schema in TOOL_SCHEMAS:
    function = schema["function"]
    if function["name"] == "http_get":
        function["description"] = "Fetch only https://example.com/"
        function["parameters"]["properties"]["url"]["description"] = (
            "Must be exactly https://example.com/ including the trailing slash."
        )
    elif function["name"] == "read_file":
        function["description"] = (
            "Read a .txt file relative to data/; pass notes.txt, not data/notes.txt."
        )
        function["parameters"]["properties"]["path"]["description"] = (
            "A relative .txt filename under data/, for example notes.txt. Do not add data/ prefix."
        )


def call_model(messages, stream, step):
    """Call Groq and trace only message count and HTTP status, never secrets/content."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("找不到 GROQ_API_KEY，請先在 PowerShell 設定 Groq API Key。")

    record(stream, step, "request", messages=len(messages))
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "tool_choice": "auto",
        "parallel_tool_calls": False,
        "max_completion_tokens": 2048,
        "reasoning_effort": "low",
        "include_reasoning": False,
    }
    response = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=TIMEOUT,
    )
    record(stream, step, "response", status=response.status_code)
    print("status:", response.status_code)

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("Groq API 回應不是有效 JSON。") from exc

    if not response.ok:
        detail = data.get("error", data) if isinstance(data, dict) else data
        # Do not put potentially sensitive full response bodies in the JSONL trace.
        raise RuntimeError(f"Groq API 呼叫失敗：{detail}")

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Groq API 回應缺少 choices[0].message。") from exc
    if not isinstance(message, dict):
        raise RuntimeError("Groq API 的 assistant message 格式不正確。")
    return message


def run(task, stream, dry_run=False):
    """Run an Agent Loop and trace each model/tool/stop decision."""
    messages = [{"role": "user", "content": task}]

    for step in range(1, MAX_STEPS + 1):
        try:
            message = call_model(messages, stream, step)
        except requests.Timeout:
            record(stream, step, "stop", reason="timeout")
            print(f"step {step} stop  reason timeout")
            return None

        calls = message.get("tool_calls") or []
        if not calls:
            record(stream, step, "stop", reason="final")
            print(f"step {step} final  messages {len(messages)}")
            answer = message.get("content")
            print("reply:", answer)
            return answer

        # Preserve the required assistant -> tool message ordering.
        messages_before_assistant = len(messages)
        messages.append(message)
        for call in calls:
            name = call["function"]["name"]
            result = guarded(name, call["function"]["arguments"], dry_run)
            preview = result.get("result", {}).get("preview", False)
            error_type = result.get("error", {}).get("type")
            record(
                stream,
                step,
                "tool",
                tool=name,
                call_id=call["id"],
                ok=result["ok"],
                preview=preview,
                error=error_type,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
            print(
                f"step {step} tool_call  {name}  ok {result['ok']}"
                f"  preview {preview}  error {error_type}"
                f"  messages {messages_before_assistant} -> {len(messages)}"
            )
            messages_before_assistant = len(messages)

    record(stream, MAX_STEPS, "stop", reason="max_steps")
    print(f"max_steps {MAX_STEPS} reached  messages {len(messages)}")
    return None


if __name__ == "__main__":
    task = (
        "先使用 read_file 讀取 notes.txt（工具路徑以 data/ 為根目錄，請不要再加 data/ 前綴），再說明筆記內容。"
        "如果成功，請簡短摘要；如果失敗，請說明原因。"
    )
    trace_path = Path(__file__).parent / "agent_trace.jsonl"
    try:
        with open(trace_path, "w", encoding="utf-8") as stream:
            print("API provider: Groq")
            print("model:", MODEL)
            print("MAX_STEPS:", MAX_STEPS)
            print("TIMEOUT:", TIMEOUT)
            print("dry_run: False")
            print("trace:", trace_path)
            run(task, stream, dry_run=False)
    except requests.RequestException as exc:
        print(f"HTTP/network error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
