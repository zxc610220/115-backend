"""Week 6 integrated CLI Agent Runtime.

Uses the Groq Chat Completions API, Week 4 tool schemas, Week 5 guardrails,
JSONL tracing, and a Week 6 duplicate identical-tool-call guard.
"""

import argparse
import copy
import json
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
WEEK4_DIR = ROOT / "week4"
WEEK5_DIR = ROOT / "week5"

for directory in (WEEK4_DIR, WEEK5_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from week4_multi_tools import (  # noqa: E402
    MODEL as WEEK4_MODEL,
    TOOL_SCHEMAS as WEEK4_TOOL_SCHEMAS,
)
from week5_guard import fail, guarded, record  # noqa: E402


API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", WEEK4_MODEL)
MAX_STEPS = int(os.getenv("MAX_STEPS", "6"))
TIMEOUT = float(os.getenv("TIMEOUT", "60"))
MAX_IDENTICAL_TOOL_CALLS = 1

if MAX_STEPS < 1 or TIMEOUT <= 0:
    raise ValueError("MAX_STEPS and TIMEOUT must be positive")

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
            "Read a .txt file relative to week5/data/; pass only the filename, "
            "for example notes.txt or missing.txt."
        )
        function["parameters"]["properties"]["path"]["description"] = (
            "A relative .txt filename under week5/data/. Do not include a directory prefix."
        )


def call_fingerprint(name, arguments):
    """Canonicalize tool name + arguments so key ordering does not bypass the guard."""
    try:
        parsed = json.loads(arguments)
        normalized = json.dumps(
            parsed, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
    except (TypeError, ValueError):
        normalized = repr(arguments)
    return f"{name}|{normalized}"


def dispatch_with_repeat_guard(name, arguments, seen_calls, dry_run=False):
    """Reject a repeated identical tool call while allowing different arguments."""
    fingerprint = call_fingerprint(name, arguments)
    count = seen_calls.get(fingerprint, 0)

    if count >= MAX_IDENTICAL_TOOL_CALLS:
        return fail(
            name,
            "duplicate_call_limit",
            "the same tool with the same arguments was already executed",
            allowed=MAX_IDENTICAL_TOOL_CALLS,
            previous_calls=count,
        )

    seen_calls[fingerprint] = count + 1
    return guarded(name, arguments, dry_run=dry_run)


def call_model(messages, stream, step):
    """Call Groq and log only safe metadata."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("找不到 GROQ_API_KEY，請先設定環境變數。")

    record(stream, step, "request", messages=len(messages))
    response = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": messages,
            "tools": TOOL_SCHEMAS,
            "tool_choice": "auto",
            "parallel_tool_calls": False,
            "max_completion_tokens": 2048,
            "reasoning_effort": "low",
            "include_reasoning": False,
        },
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
        raise RuntimeError(f"Groq API 呼叫失敗：{detail}")

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Groq API 回應缺少 choices[0].message。") from exc

    if not isinstance(message, dict):
        raise RuntimeError("Groq API 的 assistant message 格式不正確。")
    return message


def run(task, stream, dry_run=False):
    """Execute the integrated Agent Loop and write a JSONL trace."""
    messages = [{"role": "user", "content": task}]
    seen_calls = {}

    for step in range(1, MAX_STEPS + 1):
        try:
            assistant_message = call_model(messages, stream, step)
        except requests.Timeout:
            record(stream, step, "stop", reason="timeout")
            print(f"step {step} stop  reason timeout")
            return None
        except RuntimeError:
            record(stream, step, "stop", reason="api_error")
            raise

        tool_calls = assistant_message.get("tool_calls") or []
        if not tool_calls:
            record(stream, step, "stop", reason="final")
            print(f"step {step} final  messages {len(messages)}")
            answer = assistant_message.get("content")
            print("reply:", answer)
            return answer

        # Append assistant tool-call message before the matching tool results.
        before = len(messages)
        messages.append(assistant_message)

        for tool_call in tool_calls:
            function = tool_call["function"]
            name = function["name"]
            arguments = function["arguments"]
            result = dispatch_with_repeat_guard(
                name, arguments, seen_calls, dry_run=dry_run
            )

            preview = result.get("result", {}).get("preview", False)
            error_type = result.get("error", {}).get("type")
            record(
                stream,
                step,
                "tool",
                tool=name,
                call_id=tool_call["id"],
                ok=result["ok"],
                preview=preview,
                error=error_type,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

            if error_type == "duplicate_call_limit":
                print(
                    f"step {step} tool_call  {name}  ok False"
                    f"  error.type {error_type}"
                    f"  messages {before} -> {len(messages)}"
                )
            else:
                print(
                    f"step {step} tool_call  {name}  ok {result['ok']}"
                    f"  preview {preview}  error {error_type}"
                    f"  messages {before} -> {len(messages)}"
                )
            before = len(messages)

    record(stream, MAX_STEPS, "stop", reason="max_steps")
    print(f"max_steps {MAX_STEPS} reached  messages {len(messages)}")
    return None


def build_parser():
    parser = argparse.ArgumentParser(
        description="A traceable Groq CLI agent with guarded local tools."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview tool actions without reading files or making tool HTTP requests.",
    )
    parser.add_argument("task", help="Task instruction sent to the Agent.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    trace_path = ROOT / "demo.jsonl"

    try:
        with open(trace_path, "w", encoding="utf-8") as stream:
            print("API provider: Groq")
            print("model:", MODEL)
            print("MAX_STEPS:", MAX_STEPS)
            print("TIMEOUT:", TIMEOUT)
            print("dry_run:", args.dry_run)
            print("trace:", trace_path)
            run(args.task, stream, dry_run=args.dry_run)
    except requests.RequestException as exc:
        print(f"HTTP/network error: {exc}", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
