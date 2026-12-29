"""Week 3: Agent execution loop using the Groq Chat Completions API.

API credentials are read from the GROQ_API_KEY environment variable.
The model can be overridden with GROQ_MODEL.
Do not hard-code API keys or commit a local .env file.
"""

import json
import os
import sys
from urllib.parse import urlparse

import requests

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_STEPS = 5

HTTP_GET_TOOL = {
    "type": "function",
    "function": {
        "name": "http_get",
        "description": "Fetch a URL with HTTP GET. Return status code and a short body summary.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Absolute http(s) URL to fetch.",
                }
            },
            "required": ["url"],
        },
    },
}


def call_model(messages):
    """Send the full conversation state to Groq and return its assistant message."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "找不到 GROQ_API_KEY。請先在終端機設定 Groq API Key，再執行程式。"
        )

    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": [HTTP_GET_TOOL],
        "tool_choice": "auto",
        "parallel_tool_calls": False,
        "max_completion_tokens": 1024,
        "reasoning_effort": "low",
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
        error_detail = data.get("error", data) if isinstance(data, dict) else data
        raise RuntimeError(f"Groq API 呼叫失敗：{error_detail}")

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            f"Groq API 回應缺少 choices[0].message：{data}"
        ) from exc

    if not isinstance(message, dict):
        raise RuntimeError("Groq API 的 assistant message 格式不正確。")

    return message


def http_get(url):
    """Fetch a web page and return its HTTP status and a short body summary."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("http_get 的 url 必須是有效的 http 或 https 網址。")

    response = requests.get(url, timeout=10)
    return {
        "status_code": response.status_code,
        "body_summary": response.text[:120],
    }


def dispatch(name, arguments):
    """Execute the tool requested by the model."""
    if name != "http_get":
        raise ValueError(f"unknown tool: {name}")

    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as exc:
        raise ValueError(f"http_get arguments 不是有效 JSON：{exc}") from exc

    if not isinstance(args, dict) or not isinstance(args.get("url"), str):
        raise ValueError("http_get arguments 必須是包含字串 url 的 JSON 物件。")

    return http_get(args["url"])


def run(task):
    """Run the agent until it returns a final answer or reaches MAX_STEPS."""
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

        # Append the assistant tool-call message before appending tool results.
        messages.append(assistant_message)

        tool_names = []
        for tool_call in tool_calls:
            function_info = tool_call["function"]
            tool_name = function_info["name"]
            tool_arguments = function_info["arguments"]
            tool_names.append(tool_name)

            result = dispatch(tool_name, tool_arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "name": tool_name,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

        names = ", ".join(tool_names)
        print(f"step {step} tool_call  {names}  messages {before} -> {len(messages)}")

    print(f"max_steps {MAX_STEPS} reached  messages {len(messages)}")
    return None


if __name__ == "__main__":
    TASK = (
        "請依序分成兩個不同的工具呼叫輪次完成任務，而且每一輪只能呼叫一次 http_get。"
        "第一輪先使用 http_get 抓取 https://example.com；"
        "收到第一個工具結果後，第二輪才使用 http_get 抓取 https://example.org。"
        "不可在同一輪同時提出兩個 tool_calls。"
        "收到第二個工具結果後，請用繁體中文簡短比較兩個網站的回傳內容。"
    )

    try:
        print("API provider: Groq")
        print("model:", MODEL)
        run(TASK)
    except requests.RequestException as exc:
        print(f"HTTP/network error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
