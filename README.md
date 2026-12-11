# TechViet Retail · AI CRM Copilot

Workspace cho Sales, Chăm sóc khách hàng và AI Engineer. Copilot tra cứu chính sách có trích dẫn, đọc dữ liệu CRM, chấm điểm lead và tạo ticket hoặc lead sau khi được xác nhận.

## Chạy nhanh trong 3 bước

Yêu cầu Python 3.11+ và Node.js 22.12+. Chạy các lệnh sau từ thư mục gốc trên PowerShell.

1. **Cài phụ thuộc.**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
   npm --prefix frontend ci
   ```

2. **Seed, lập chỉ mục và khởi động.**

   ```powershell
   .\scripts\dev.ps1 -Initialize -Mock
   ```

   `-Initialize` chạy seed 10 bảng SQLite và lập chỉ mục 4 tài liệu mẫu trong Qdrant. Sau lần đầu, chạy `.\scripts\dev.ps1 -Mock` để dùng lại dữ liệu. Script hiển thị đường dẫn thư mục log. Nhấn Ctrl+C để dừng cả hai dịch vụ.

3. **Đăng nhập và thử Copilot.** Chọn tài khoản demo Admin để thử toàn bộ workspace. Dùng menu tài khoản để chuyển nhanh sang Sales, Support hoặc AI Engineer. [Giao diện React](http://127.0.0.1:5173) · [Swagger UI](http://127.0.0.1:8000/docs)

Dữ liệu mặc định nằm trong `backend/data/`. Nếu đã lưu **Default Provider** trong Settings, giá trị đó được ưu tiên hơn `PRIMARY_PROVIDER`. Chọn **Mock** trên thanh provider của Copilot để thử một lượt riêng.

## Giao diện & Demo

### AI Copilot (SSE Streaming · Multi-step Bảo hành · Execution Trace)
![AI Copilot Multi-step Streaming](docs/screenshots/ai-copilot-multistep.png)

### AI Monitoring (Overview · Latency · Tool Distribution)
![AI Monitoring Overview](docs/screenshots/ai-monitoring.png)

## Dùng provider live

Nếu chưa có `backend/.env`, sao chép `backend/.env.example` và điền khóa của provider. Với OpenRouter, đặt `PRIMARY_PROVIDER=openrouter`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL_PRIMARY=nvidia/nemotron-3.5-lightning:free` và `OPENROUTER_REASONING_EFFORT=none`. Chạy `.\scripts\dev.ps1`, rồi dùng **Auto** hoặc chọn thẳng **OpenRouter** trong Copilot.

**Settings** chỉ dành cho Admin. Các thay đổi về provider mặc định, nhiệt độ, RAG Top-K, giới hạn token, fallback và xác nhận ghi có hiệu lực ở lượt tiếp theo. Chuỗi dự phòng lấy từ `LLM_PROVIDER_CHAIN`. API Settings trả trạng thái cấu hình của từng provider. [Cấu hình mẫu](backend/.env.example)

Qdrant chạy cục bộ theo mặc định. Để dùng Qdrant server, điền `QDRANT_URL`, `QDRANT_API_KEY` và chọn một collection dành cho tài liệu CRM trước khi chạy ingest.

## Kiến trúc

```mermaid
flowchart LR
    UI["React / Vite"] -->|JWT| API["FastAPI / RBAC"]
    API --> CRM["CRM / Monitoring / Settings"]
    API --> AG["Copilot Orchestrator"]
    AG --> LLM["OpenAI SDK adapters / Mock"]
    AG --> RAG["Tra cứu chính sách"]
    RAG --> Q[("Qdrant")]
    AG --> SQL["SQL chỉ đọc"]
    AG --> WRITE["Xác nhận ghi CRM"]
    CRM --> DB[("SQLite")]
    SQL --> DB
    WRITE --> DB
```

Copilot chạy tối đa ba bước trong một lượt. Với yêu cầu bảo hành theo mã đơn, hệ thống đọc đơn hàng, truy xuất chính sách và đề xuất mở ticket nếu đủ điều kiện. JWT kiểm soát quyền gọi API và công cụ. Admin và AI Engineer có thể xem trace kỹ thuật. [Đặc tả dự án](docs/SPEC.md)

## Thử luồng API qua HTTP

Ví dụ dùng dữ liệu mẫu và tùy chọn **Require Confirmation** đang bật.

```powershell
$api = 'http://127.0.0.1:8000'
$login = Invoke-RestMethod "$api/api/auth/demo-login" -Method Post -ContentType 'application/json' -Body '{"role":"admin"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }
$message = 'Kiểm tra đơn hàng DH001 còn bảo hành không, nếu còn hãy tạo yêu cầu sửa chữa màn hình.'

$chatBody = @{ message = $message; provider_override = 'mock' } | ConvertTo-Json
$chat = Invoke-RestMethod "$api/api/copilot/chat" -Method Post -Headers $headers -ContentType 'application/json' -Body $chatBody
$chat.tool_trace.steps | Select-Object tool

$confirmBody = @{ action_id = $chat.pending_action.action_id; confirmed = $true } | ConvertTo-Json
$ticket = Invoke-RestMethod "$api/api/copilot/confirm-action" -Method Post -Headers $headers -ContentType 'application/json' -Body $confirmBody
$ticket.result.ticket_code

Invoke-RestMethod "$api/api/monitoring/logs/$($chat.log_id)" -Headers $headers

$settings = Invoke-RestMethod "$api/api/settings" -Headers $headers
$settings.PSObject.Properties.Remove('providers')
$settings.rag_top_k = 1
Invoke-RestMethod "$api/api/settings" -Method Put -Headers $headers -ContentType 'application/json' -Body ($settings | ConvertTo-Json)
```

## Kiểm thử

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -v
..\.venv\Scripts\python.exe scripts/run_eval.py
Pop-Location
npm --prefix frontend run build
npm --prefix frontend run lint
```

`run_eval.py` dùng SQLite và Qdrant tạm để đánh giá 15 câu hỏi trong `backend/data/eval_dataset.json`. Bộ đánh giá kiểm tra thứ tự công cụ, kết quả SQL, trích dẫn, nhật ký và việc ghi CRM trước xác nhận. Có thể chỉ định `--dataset` và `--report`. [Báo cáo đánh giá](docs/eval_report.md)

| Kiểm tra | Kết quả |
| --- | --- |
| `pytest -v` | **41/41 passed** (100%) |
| `scripts/run_eval.py` | **15/15 passed**, **0** bản ghi tự ý ghi trước xác nhận |
| `SSE Streaming TTFT` | **27.6 ms** (Mock · latency 72.0 ms); **659.8 – 3675.3 ms** (Live LLM `gemini-3.5-flash-lite` qua auto-fallback từ OpenRouter · latency **1049.4 – 4107.7 ms**) |
| Frontend `lint` & `build` | **0 lỗi** (`eslint .` và `tsc && vite build`) |
| Windows dev launcher | FastAPI và Vite khởi động. SQLite và Qdrant báo sẵn sàng. Ctrl+C đóng cả hai cổng. |
| Smoke test qua HTTP | Admin nhận JWT. Chat bảo hành chạy đủ 3 công cụ, xác nhận chỉ ghi một ticket và trace khớp nhật ký. |
| Runtime settings | Lượt chat kế tiếp áp dụng ngay `rag_top_k=1` và `confirm_write=false`. |

Smoke test dùng FastAPI, SQLite và Qdrant cục bộ với dữ liệu tạm. Các lượt LLM dùng Mock.
