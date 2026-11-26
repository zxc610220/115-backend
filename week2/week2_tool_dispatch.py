
import json
import os
import requests

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"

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
                    "description": "Absolute http(s) URL to fetch."
                }
            },
            "required": ["url"]
        }
    }
}


def call_model(messages, tools=None):
    api_key = os.environ["GROQ_API_KEY"]

    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": 512,
        "temperature": 1,
        "top_p": 0.95
    }

    if tools is not None:
        payload["tools"] = tools

    resp = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=60
    )

    print("API status:", resp.status_code)

    data = resp.json()

    if not resp.ok:
        print("error:", data.get("error", data))
        raise SystemExit(1)

    return data["choices"][0]["message"]


def http_get(url):
    if url != "https://example.com":
        raise ValueError("Unexpected URL")

    resp = requests.get(url, timeout=10, allow_redirects=False)

    return {
        "status_code": resp.status_code,
        "body_summary": resp.text[:120]
    }


def dispatch(name, arguments):
    if name != "http_get":
        raise ValueError(f"unknown tool: {name}")

    args = json.loads(arguments)
    return http_get(args["url"])


if __name__ == "__main__":
    messages = [
        {
            "role": "user",
            "content": "用 http_get 抓取 https://example.com，然後用一句話說明你看到什麼。"
        }
    ]

    print("\n=== 第一次 API 回應 ===")

    first = call_model(messages, tools=[HTTP_GET_TOOL])

    print(json.dumps(first, ensure_ascii=False, indent=2))

    if not first.get("tool_calls"):
        raise SystemExit("沒有取得 tool_calls")

    messages.append(first)

    print("\n=== 工具執行 ===")

    for call in first["tool_calls"]:
        print("模型建議:", call["function"]["name"])
        print("arguments:", call["function"]["arguments"])

        result = dispatch(
            call["function"]["name"],
            call["function"]["arguments"]
        )

        print("程式執行:", json.dumps(
            result, ensure_ascii=False, indent=2
        ))

        messages.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "content": json.dumps(result, ensure_ascii=False)
        })

    print("\n=== 第二次 API 請求 ===")

    print(json.dumps(messages, ensure_ascii=False, indent=2))

    print("\n=== 第二次 API 回應 ===")

    final = call_model(messages)

    print("reply:", final.get("content"))
