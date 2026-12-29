# Week 4 — 真實 Groq API 執行紀錄

## 執行環境

- API Provider：Groq
- Model：`openai/gpt-oss-120b`
- 執行程式：`week4_multi_tools.py`
- API Key：透過環境變數 `GROQ_API_KEY` 提供，未寫入本紀錄。

## 完整執行輸出

```text
API provider: Groq
model: openai/gpt-oss-120b
available tools: http_get, read_file
status: 200
step 1 tool_call  read_file  ok False  error.type file_not_found  messages 1 -> 3
status: 200
step 2 tool_call  http_get  ok True  status_code 200  messages 3 -> 5
status: 200
step 3 final  messages 5  stop: no tool_calls
reply: **讀檔失敗原因**
- 使用 read_file 嘗試讀取 notes.txt 時，系統回傳 file_not_found，表示目前工作目錄中找不到該檔案，或檔名、路徑有誤。

**HTTP 取得結果**
- 改以 http_get 取得 https://example.com/ 成功，回傳的 HTTP 狀態碼為 200（OK）。
- 網頁摘要（前幾行 HTML）為：

<!doctype html><html lang=en><head><meta charset=utf-8><link rel=icon href=data:,><meta name=viewport content="width=dev...

因此，檔案不存在導致讀取失敗，改以 HTTP 方式取得的網頁內容正常回應，狀態碼 200，並提供了該網站的 HTML 開頭摘要。
```

## 驗收結果

| 檢查項目 | 結果 |
|---|---|
| Groq API 三次回應 | HTTP 200 |
| 第一輪工具呼叫 | `read_file`，`ok: false` |
| 錯誤類型 | `file_not_found` |
| 第二輪工具呼叫 | `http_get`，`ok: true` |
| HTTP 狀態碼 | 200 |
| 第三輪模型回覆 | `final`，無 `tool_calls` |
| messages 數量 | 1 → 3 → 5 |
| 模型最終回答 | 有說明讀檔失敗原因及替代工具結果 |

**結論：** 本次為真實 Groq API 執行。Agent 收到 `read_file` 的 `file_not_found` 錯誤後，下一輪改用 `http_get` 成功取得網頁，最後產生 final answer。符合 Week 4 要求的失敗回填與替代工具流程。
