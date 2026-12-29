"""Week 4: Multi-tool Agent Loop with structured error feedback.

Provider: Groq Chat Completions API
Default model: openai/gpt-oss-120b

Set GROQ_API_KEY in the environment. Never hard-code or commit API keys.
"""

import json
import os
import sys

import requests

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_STEPS = 6


HTTP_GET_SCHEMA = {
    "type": "function",
    "function": {
        "name": "http_get",
        "description": (
            "Fetch a URL over HTTP GET. Return the HTTP status code and a "
            "short body summary. HTTP 404 is still a completed HTTP request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Absolute http(s) URL.",
                }
            },
            "required": ["url"],
        },
    },
}

READ_FILE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": (
            "Read a UTF-8 text file from the current working directory. "
            "Return the first 200 characters."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the current working directory.",
                }
            },
            "required": ["path"],
        },
    },
}


def http_get(url):
    """Fetch a web page; an HTTP 404 is a valid HTTP result, not a tool error."""
    response = requests.get(url, timeout=10)
    return {
        "status_code": response.status_code,
        "body_summary": response.text[:120],
    }


def read_file(path):
    """Read a UTF-8 text file and return at most its first 200 characters."""
    with open(path, "r", encoding="utf-8") as handle:
        return {"path": path, "text": handle.read(200)}


# Each tool's schema and Python handler live in one registry entry.
TOOLS = {
    "http_get": {"schema": HTTP_GET_SCHEMA, "handler": http_get},
    "read_file": {"schema": READ_FILE_SCHEMA, "handler": read_file},
}

# Derive the API schema list from the registry; do not maintain a second copy.
TOOL_SCHEMAS = [tool["schema"] for tool in TOOLS.values()]


def ok(tool, result):
    """Return a JSON-serializable success envelope."""
    return {"ok": True, "tool": tool, "result": result}


def fail(tool, error_type, message, **extra):
    """Return a JSON-serializable failure envelope."""
    return {
        "ok": False,
        "tool": tool,
        "error": {"type": error_type, "message": message, **extra},
    }


def dispatch(name, arguments):
    """Validate and execute a registered tool without leaking exceptions to run()."""
    tool = TOOLS.get(name)
    if tool is None:
        return fail(
            name,
            "unknown_tool",
            f"no tool named {name}",
            available=sorted(TOOLS),
        )

    if not isinstance(arguments, str):
        return fail(
            name,
            "bad_arguments_json",
            "arguments must be a JSON string",
            received=str(arguments)[:200],
        )

    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as exc:
        return fail(
            name,
            "bad_arguments_json",
            str(exc),
            received=arguments[:200],
        )

    if not isinstance(args, dict):
        return fail(
            name,
            "bad_arguments_json",
            "arguments must decode to a JSON object",
            received=arguments[:200],
        )

    required = tool["schema"]["function"]["parameters"].get("required", [])
    missing = [key for key in required if key not in args]
    if missing:
        return fail(
            name,
            "missing_argument",
            f"missing: {', '.join(missing)}",
            expected=required,
            received=list(args),
        )

    try:
        result = tool["handler"](**args)
        return ok(name, result)
    except FileNotFoundError:
        return fail(
            name,
            "file_not_found",
            f"no file at {args.get('path')}",
            path=args.get("path"),
        )
    # Timeout is a RequestException subclass, so it must be caught first.
    except requests.Timeout:
        return fail(
            name,
            "timeout",
            "the server accepted the connection but did not answer before timeout",
            url=args.get("url"),
        )
    except requests.RequestException as exc:
        return fail(
            name,
            "connection_error",
            str(exc),
            url=args.get("url"),
        )
    except Exception as exc:
        # Convert unexpected tool errors to data; never return a traceback to the model.
        return fail(
            name,
            "tool_crashed",
            f"{type(exc).__name__}: {exc}",
        )


def call_model(messages):
    """Send the full conversation to Groq and return the assistant message."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "找不到 GROQ_API_KEY。請先在 PowerShell 設定 Groq API Key。"
        )

    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "tool_choice": "auto",
        # GPT-OSS on Groq does not support parallel local tool calls.
        "parallel_tool_calls": False,
        "max_completion_tokens": 2048,
        "reasoning_effort": "low",
        # GPT-OSS does not accept reasoning_format; use include_reasoning instead.
        "include_reasoning": False,
    }

    response = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    print("status:", response.status_code)

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"Groq API 回應不是有效 JSON：{response.text[:500]}"
        ) from exc

    if not response.ok:
        detail = data.get("error", data) if isinstance(data, dict) else data
        raise RuntimeError(f"Groq API 呼叫失敗：{detail}")

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            f"Groq API 回應缺少 choices[0].message：{data}"
        ) from exc

    if not isinstance(message, dict):
        raise RuntimeError("Groq API 的 assistant message 格式不正確。")

    return message


def run(task):
    """Run the agent loop; tool failures are fed back as normal tool messages."""
    messages = [{"role": "user", "content": task}]

    for step in range(1, MAX_STEPS + 1):
        before = len(messages)
        assistant_message = call_model(messages)
        tool_calls = assistant_message.get("tool_calls") or []

        if not tool_calls:
            print(f"step {step} final  messages {before}  stop: no tool_calls")
            final_answer = assistant_message.get("content")
            print("reply:", final_answer)
            return final_answer

        # The assistant tool-call message must precede its tool result messages.
        messages.append(assistant_message)

        for tool_call in tool_calls:
            name = tool_call["function"]["name"]
            arguments = tool_call["function"]["arguments"]
            result = dispatch(name, arguments)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

            if result["ok"]:
                detail = f"status_code {result['result'].get('status_code', 'n/a')}"
            else:
                detail = f"error.type {result['error']['type']}"

            print(
                f"step {step} tool_call  {name}  ok {result['ok']}  {detail}"
                f"  messages {before} -> {len(messages)}"
            )

    print(f"max_steps {MAX_STEPS} reached  messages {len(messages)}")
    return None


if __name__ == "__main__":
    TASK = (
        "請依照以下順序完成任務，不要跳過第一步："
        "第一步，呼叫 read_file 讀取 notes.txt。"
        "如果收到 file_not_found 錯誤，請在下一輪改用 http_get 抓取 https://example.com/。"
        "最後用繁體中文說明讀檔失敗的原因，以及 http_get 的 HTTP 狀態碼和網頁摘要。"
    )

    try:
        print("API provider: Groq")
        print("model:", MODEL)
        print("available tools:", ", ".join(sorted(TOOLS)))
        run(TASK)
    except requests.RequestException as exc:
        print(f"HTTP/network error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
