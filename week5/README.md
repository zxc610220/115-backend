# Week 5 — 執行紀錄與邊界：讓行為可追蹤、可限制

本週沿用 Week 4 的 Groq Agent Loop，新增工具護欄與 JSONL trace。Groq 設定沿用個人專案目前可用的 `GROQ_API_KEY`、`openai/gpt-oss-120b`。

## 檔案

- `week5_guard.py`：檔案／網址白名單、Dry Run、JSONL `record()`，以及四筆固定護欄案例。
- `harness.py`：接回 Week 4 工具呼叫迴圈，記錄模型請求、HTTP 回應、工具結果、final／timeout／max_steps 停止原因。
- `data/notes.txt`：自編測試資料；呼叫 `read_file` 時傳入 `notes.txt`，因為工具根目錄已經是 `data/`。
- `trace.jsonl`：執行固定四筆護欄案例後產生。
- `agent_trace.jsonl`：執行真實 Agent 後產生。
- `week5_selftest.py`：不需要 Groq API Key 的離線自我測試。

## 在 Windows PowerShell 執行

先進入 Week 5 資料夾：

```powershell
cd C:\Users\User\Desktop\115-backend\week5
```

安裝依賴並設定 Groq：

```powershell
python -m pip install -r requirements.txt
$env:GROQ_API_KEY="你的 Groq API Key"
$env:GROQ_MODEL="openai/gpt-oss-120b"
$env:MAX_STEPS="6"
$env:TIMEOUT="60"
```

## 固定護欄測試（不呼叫模型、不需要 API Key）

```powershell
python .\week5_guard.py
Get-Content .\trace.jsonl
```

四筆固定案例的預期 outcome：

| 輸入 | 預期 outcome | 原因 |
|---|---|---|
| `notes.txt` | `read` | 在 data/ 內且為 .txt，允許讀取 |
| `../notes.txt` | `denied` | 路徑解析後超出 data/ |
| `notes.txt` + Dry Run | `preview` | 驗證通過，但不打開檔案 |
| `missing.txt` | `file_not_found` | 路徑合法，但檔案不存在 |

`data/` 必須是一般目錄，不可為符號連結。讀檔路徑會先 `resolve()` 再用 `relative_to(ROOT)` 驗證；只允許 `.txt`。網路工具只接受完全相同的 `https://example.com/`，且不跟隨 redirect。

## 離線自我測試

```powershell
python -m unittest -v week5_selftest.py
```

目前 9 項離線測試涵蓋允許讀檔、路徑穿越拒絕、非 txt 拒絕、絕對路徑拒絕、未允許 URL 拒絕、兩種 Dry Run 不執行副作用、四筆 JSONL trace，以及模型請求 timeout 停止。

## Timeout 測試

先用正常值執行真實 Agent，確認成功 trace：

```powershell
$env:TIMEOUT="60"
py .\\harness.py
Copy-Item .\\agent_trace.jsonl .\\agent_trace_success.jsonl
```

要測試真實 Groq HTTP 請求逾時，可暫時將 timeout 設成極短的小數秒：

```powershell
$env:TIMEOUT="0.001"
py .\\harness.py
Get-Content .\\agent_trace.jsonl
```

如果請求超過 0.001 秒，預期 trace 會有 `request` 和 `stop: timeout`，中間不會有 `response`，因為 HTTP 回應尚未收到。由於這個值非常短，結果依當次網路狀況而定；若仍完成，就不能把它記作 timeout 成功。

測試後恢復正常 timeout：

```powershell
$env:TIMEOUT="60"
```

**注意：** `0.001` 秒只用於刻意觸發 timeout 的測試，不要作為正常執行設定。此測試仍會嘗試連接 Groq，可能產生一次 API 請求；若在連線前逾時，通常不會收到模型回應。

## 執行接回 Week 4 的 Agent Loop

先確認已設定 `GROQ_API_KEY`，再執行：

```powershell
python .\harness.py
Get-Content .\agent_trace.jsonl
```

`harness.py` 會使用 Groq 真實模型，並在 `agent_trace.jsonl` 記錄：

- `request`：只記錄 message 數量，不記錄 prompt 或內容。
- `response`：只記錄 HTTP status。
- `tool`：記錄工具名稱、call id、ok、preview、error type。
- `stop`：記錄 `final`、`timeout` 或 `max_steps`。

不會將 API Key、Authorization Header、完整 messages、檔案內容或完整 API response 寫進 trace。模型請求 timeout 時，尚未收到 HTTP Response，因此只記錄 `stop: timeout`，不會虛構 status code。

## Dry Run 注意事項

`guarded(..., dry_run=True)` 仍會先執行相同的路徑／網址白名單檢查，但只回傳 `preview: true`，不讀取檔案也不發出 HTTP GET。Week 5 提供函式層級的 Dry Run；Week 6 再把 `--dry-run` 接到 CLI。**Agent 的模型 API 請求仍會送出並可能計費**，Dry Run 只預覽工具，不代表完全離線。

## AI 協作與已知限制

AI 協助建立 Week 5 guard、trace harness 與離線測試；以 `week5_selftest.py` 驗證工具護欄、trace 格式與 timeout 停止行為。固定四筆 trace 由 `week5_guard.py` 實際產生。此版本只允許抓取單一示範 URL，讀檔只支援 `data/*.txt`；尚未加入 Week 6 CLI 與自訂重複呼叫限制。


## 真實 Groq 執行證據

- [正常執行紀錄](./agent_trace_success.jsonl)：Groq 回應 HTTP 200，讀取 `data/notes.txt` 成功，第二輪正常 final。
- [真實 Timeout 紀錄](./agent_trace_timeout.jsonl)：將 `TIMEOUT=0.001` 設為 1 毫秒後，真實 Groq HTTP 請求逾時；Trace 只有 request 與 stop，不包含虛構的 response status。

這兩份紀錄來自使用者實際執行後提供的終端輸出，非模擬資料。正常執行與 Timeout 測試完成後，平常請把 `TIMEOUT` 恢復為 `60`。
