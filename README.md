# 115-backend — Agent Runtime Lab

本專案依課程「從模型 API 到執行迴圈：六週實作」逐週完成，最後以 Repository 根目錄的 `harness.py` 提供單一 CLI Agent 入口。

## 環境

- Python 3.10+
- Groq API Key
- Groq 模型：`openai/gpt-oss-120b`
- Python 套件：`requests`

## 安裝與設定（Windows PowerShell）

在 Repository 根目錄：

```powershell
py -m pip install -r week5/requirements.txt
$env:GROQ_API_KEY="你的 Groq API Key"
$env:GROQ_MODEL="openai/gpt-oss-120b"
$env:MAX_STEPS="6"
$env:TIMEOUT="60"
```

不要把 API Key 寫進程式或提交到 GitHub。Repository 的 `.gitignore` 已忽略 `.env` 與 Python cache。

## 單一 CLI 入口

Dry Run 只預覽工具動作；模型 API 仍會呼叫並可能計費：

```powershell
py .\\harness.py --dry-run "Read notes.txt once and report the planned action."
Copy-Item .\\demo.jsonl .\\preview.jsonl
```

正式整合驗收任務：

```powershell
py .\\harness.py "Read missing.txt first. If it fails, fetch https://example.com/ and explain both results."
Get-Content .\\demo.jsonl
```

每次執行都會覆寫根目錄的 `demo.jsonl`，請先備份要保留的紀錄。

## 工具與限制

| 工具 | 功能 | 限制 |
|---|---|---|
| `read_file` | 讀取 UTF-8 文字 | 只允許 `week5/data/*.txt` |
| `http_get` | 取得網頁摘要 | 只允許 `https://example.com/` |

Agent 會將 assistant tool-call 訊息 append 到 messages，再 append 對應的 tool result，接著送出下一輪模型請求。遇到工具錯誤會回填結構化結果，供模型決定下一步。

## 設定與停止條件

- `GROQ_API_KEY`：Groq API 金鑰。
- `GROQ_MODEL`：模型，預設 `openai/gpt-oss-120b`。
- `MAX_STEPS`：Agent 最大迴圈輪數，預設 6。
- `TIMEOUT`：單次模型 HTTP 請求 timeout 秒數，預設 60。
- `--dry-run`：檢查並預覽工具動作，不執行本機讀檔或工具 HTTP GET。
- `stop: final`：模型沒有再要求工具，任務結束。
- `stop: timeout`：模型 HTTP 請求逾時。
- `stop: max_steps`：達到最大迴圈輪數。
- `stop: api_error`：模型 API 回應錯誤。

## 執行紀錄與安全

`demo.jsonl` 記錄模型 request 的 messages 數量、HTTP response status、工具名稱／成功狀態／preview／error，以及停止原因。Trace 不記錄 API Key、Authorization Header、完整 messages 或讀取到的檔案內容。

## 自訂功能：重複工具呼叫限制

同一任務內，相同工具名稱及正規化後的 arguments 最多執行一次。再次要求完全相同的工具呼叫會得到 `duplicate_call_limit`，但同一工具讀取不同檔案仍允許。

執行前後比較（使用固定替身呼叫，不消耗 Groq API）：

```powershell
py .\\week6\\repeat_guard_comparison.py
```

Week 6 替身模型測試位於 `week6/week6_selftest.py`。

## 測試

Week 5 測試需在 `week5` 資料夾執行：

```powershell
cd .\\week5
py -m unittest -v week5_selftest.py
py .\\week5_guard.py
cd ..
```

Week 6 測試需在 Repository 根目錄執行：

```powershell
py -m unittest -v week6.week6_selftest
```

## 週次內容

- `week1/`：單次模型 API 呼叫。
- `week2/`：工具描述與分派。
- `week3/`：Agent Loop 與多輪 messages。
- `week4/`：多工具、錯誤回填。
- `week5/`：工具護欄、Timeout、JSONL trace。
- `harness.py`：整合 CLI、Dry Run、自訂重複呼叫限制。
- `week6/`：Week 6 自訂功能測試與說明。

## AI 協作說明

AI 協助程式結構整理、整合 CLI、測試案例及文件撰寫。使用者透過離線測試、Groq API 實際執行與 JSONL trace 檢查程式行為。提交前請檢查 Git 歷史、移除個資與秘密，絕不可提交 API Key。
