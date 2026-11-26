# Week 2 — Tool Calling 實作紀錄

## 一、觀察紀錄表

| 步驟 | 模型建議 | 程式實際執行 |
| --- | --- | --- |
| 第一次 API 回應 | name：`http_get`；arguments：`{"url":"https://example.com"}` | 尚未執行工具，僅收到模型的工具呼叫建議。 |
| 工具執行 | 無 | 呼叫 `requests.get()`，取得 `status_code`：200，以及網頁前 120 個字元（`body_summary`）。 |
| 第二次 API 請求 | 無 | 將工具執行結果透過 `role: tool` 回傳，`tool_call_id` 與第一次 API 回應的 `id` 相同，且不再傳入 `tools`。 |
| 第二次 API 回應 | 無 | 模型根據工具結果產生最終回答：「我看到的是一個簡潔的示範網頁，顯示『Example Domain』以及說明它是用來作為範例與測試的站點。」 |

## 二、Tool-use 對話紀錄

### 1. 第一次 API 回應

```json
{
  "tool_calls": [
    {
      "id": "fc_6a2f6a56-1cab-4c03-a803-c0ad801bb14a",
      "type": "function",
      "function": {
        "name": "http_get",
        "arguments": "{\"url\":\"https://example.com\"}"
      }
    }
  ]
}
```

### 2. 工具執行

```json
{
  "status_code": 200,
  "body_summary": "<!doctype html><html lang=en><head><meta charset=utf-8><link rel=icon href=data:,><meta name=viewport content=\"width=dev"
}
```

### 3. 第二次 API 請求

```json
{
  "role": "tool",
  "tool_call_id": "fc_6a2f6a56-1cab-4c03-a803-c0ad801bb14a",
  "content": "{\"status_code\": 200, \"body_summary\": \"<!doctype html><html lang=en><head><meta charset=utf-8><link rel=icon href=data:,><meta name=viewport content=\\\"width=dev\"}"
}
```

### 4. 第二次 API 回應

```text
API status: 200

reply: 我看到的是一個簡潔的示範網頁，顯示「Example Domain」以及說明它是用來作為範例與測試的站點。
```
