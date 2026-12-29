# Week 6 — 整合驗收與自訂重複呼叫限制

Week 6 的正式入口位於 Repository 根目錄：\`harness.py\`。它將 Week 4 的工具 Schema、Week 5 的存取護欄／JSONL trace，以及本週新增的 CLI 與重複呼叫限制整合在一起。

## 自訂功能：Duplicate Identical Tool Call Guard

問題：Agent 有時會反覆要求讀取完全相同的檔案，浪費模型請求與工具執行次數。

規則：同一次任務中，相同工具名稱＋正規化後的 arguments 最多執行一次。第二次完全相同的呼叫不會執行工具，而是回傳 \`duplicate_call_limit\` 結構化錯誤；工具名稱相同但參數不同，仍可執行。

因此：
- \`read_file({"path":"notes.txt"})\` 第一次允許。
- 同樣的工具與參數第二次會被拒絕。
- \`read_file({"path":"second.txt"})\` 是不同參數，仍允許。

JSON arguments 會先正規化排序，因此只更改 JSON key 順序不能繞過限制。

## 離線測試

從 Repository 根目錄執行：

\`\`\`powershell
py -m unittest -v week6.week6_selftest
\`\`\`

測試使用替身模型驗證：重複讀取同一份檔案時，第一筆成功、第二筆被拒絕，而且錯誤會回填給下一輪模型；另外驗證依序讀取不同檔案不會被誤擋。

## 修改前後比較

Before：只有 Week 5 的路徑與工具白名單；若模型重複提出相同的 \`read_file(notes.txt)\`，每次都會再次執行。

After：新增 \`MAX_IDENTICAL_TOOL_CALLS = 1\` 與 \`call_fingerprint()\`。同一組工具與參數第二次會產生 \`duplicate_call_limit\`；不同路徑仍可正常執行。

證據由 \`week6_selftest.py\` 的替身模型測試提供：第二輪 tool result 的 \`error.type\` 是 \`duplicate_call_limit\`，且 final 回答能指出限制。這是離線測試，不是假稱真實 Groq 執行紀錄。

## CLI

從 Repository 根目錄執行。每次啟動會覆寫根目錄的 \`demo.jsonl\`。

Dry Run（工具預覽，模型 API 仍會呼叫並可能計費）：

\`\`\`powershell
py .\\harness.py --dry-run "Read notes.txt once and report the planned action."
Copy-Item .\\demo.jsonl .\\preview.jsonl
\`\`\`

正式整合任務：

\`\`\`powershell
py .\\harness.py "Read missing.txt first. If it fails, fetch https://example.com/ and explain both results."
\`\`\`

預期 trace 會包含：
1. \`read_file\` 回傳 \`file_not_found\`。
2. 下一輪使用 \`http_get\`，URL 必須是完全相同的 \`https://example.com/\`。
3. 最後記錄 \`stop: final\`。

若模型未按此順序執行，先查看每輪 messages 數量與 tool event；工具結果會被回填到下一輪模型請求。

## 安全限制與停止條件

- API Key 只從 \`GROQ_API_KEY\` 讀取，不寫入程式或 trace。
- \`read_file\` 只允許 \`week5/data/*.txt\`，拒絕絕對路徑與資料夾穿越。
- \`http_get\` 只允許 \`https://example.com/\`，不跟隨 redirect。
- Dry Run 會執行相同的白名單檢查，但不讀檔、不發出工具 HTTP GET。
- 同一組工具與參數最多執行一次。
- \`MAX_STEPS\` 限制 Agent 迴圈輪數；模型 HTTP 請求由 \`TIMEOUT\` 限制；逾時記錄 \`stop: timeout\`。
- 最終回答記錄 \`stop: final\`；用完步數記錄 \`stop: max_steps\`。

## AI 協作與驗證方式

AI 協助整理模組整合、CLI、JSONL trace 與重複呼叫限制。使用者需自行執行 Groq CLI 任務並檢查 \`demo.jsonl\`；本週替身模型測試驗證重複呼叫限制的前後差異，避免用示意輸出取代真實執行證據。

已知限制：Dry Run 仍會呼叫模型 API；工具白名單目前刻意只包含一個示範 URL；同一組工具參數在單次任務內只允許一次，若任務本身真的需要重試，需調整 policy。

## Before / After 比較紀錄

使用 Week 4／5 的工具執行器搭配固定的替身模型呼叫序列，重複提出兩次完全相同的 `read_file({"path":"notes.txt"})`：

```powershell
py .\\week6\\repeat_guard_comparison.py
```

此指令會產生 `week6/repeat_guard_comparison.jsonl`。預期差異：

- Before：兩次都由 Week 5 guard 執行，兩筆都是 `ok: true`。
- After：第一次 `ok: true`；第二次 `ok: false`，`error: duplicate_call_limit`。

這是固定替身序列的政策比較紀錄，不是 Groq API 執行紀錄。真實任務的模型呼叫與工具流程則由根目錄的 `harness.py` 和 `demo.jsonl` 驗收。
