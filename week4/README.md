# Week 4 — Multi-Tool Agent 與錯誤回填

本週沿用 Week 3 的 Groq Agent Loop，新增 `read_file`，並以 `TOOLS` 註冊表管理工具 Schema 與 Python Handler。

## 環境

- Python 3.10+
- Groq API Key（只有執行真實模型流程時需要）
- Python 套件：`requests`

安裝依賴：

```powershell
python -m pip install -r requirements.txt
```

設定 Groq（PowerShell）：

```powershell
$env:GROQ_API_KEY="你的 Groq API Key"
$env:GROQ_MODEL="openai/gpt-oss-120b"
```

執行真實 Agent：

```powershell
python .\week4_multi_tools.py
```

預設任務會先要求讀取不存在的 `week4_missing_notes_for_demo.txt`，再根據 `file_not_found` 回填改用 `http_get` 抓取 `https://example.com/`。實際工具選擇與 log 以模型當次回應為準。

## 工具與錯誤格式

- `http_get(url)`：GET 網址並回傳 `status_code`、前 120 字元摘要。HTTP 404 仍是成功完成的 HTTP 請求，因此回傳 `ok: true`。
- `read_file(path)`：讀取目前工作目錄中的 UTF-8 文字檔，最多回傳前 200 字元。
- `TOOLS`：每個 entry 同時保存 `schema` 與 `handler`；`TOOL_SCHEMAS` 由註冊表推導。
- `dispatch()`：不把工具層錯誤往外拋出，而是統一回傳 JSON 可序列化的成功或失敗 envelope。

錯誤類型包含 `unknown_tool`、`bad_arguments_json`、`missing_argument`、`file_not_found`、`timeout`、`connection_error`、`tool_crashed`。

成功格式：

```json
{"ok": true, "tool": "http_get", "result": {"status_code": 200, "body_summary": "..."}}
```

失敗格式：

```json
{"ok": false, "tool": "read_file", "error": {"type": "file_not_found", "message": "...", "path": "notes.txt"}}
```

## 不需 API Key 的七種工具層測試

在本資料夾執行：

```powershell
python -m unittest -v week4_selftest.py
```

測試涵蓋未知工具、JSON 格式錯誤、缺少必要參數、檔案不存在、本機 HTTP 200、本機 HTTP 404，以及接受連線但不回應的 timeout。另外也會測試失敗的 tool result 是否確實回填至下一輪模型 messages。

## Week 4 繳交證據

1. `week4_multi_tools.py`：兩個工具、工具註冊表、統一結果格式與錯誤回填。
2. 成功與失敗各一組真實 Groq 執行紀錄。失敗紀錄需看見 `ok False`、`error.type`，以及下一輪模型回應有提到該錯誤。

目前的程式與本機測試不會偽造 Groq 執行紀錄。真實紀錄需在設定自己的 `GROQ_API_KEY` 後執行並保存。

> 注意：本週教材的 `read_file` 尚未加入目錄白名單；路徑限制與 Dry Run 是 Week 5 的範圍。不要讓不可信任的模型或使用者輸入取得此工具的任意檔案讀取權限。
