# TechViet Retail · AI CRM Copilot

Hệ thống **AI CRM Copilot** dành cho doanh nghiệp bán lẻ công nghệ (**TechViet Retail**), kết hợp **FastAPI**, **React + TypeScript**, **SQLite** và **Qdrant** để hỗ trợ nhân viên Sales, Support và AI Engineer tra cứu chính sách có trích dẫn, truy vấn dữ liệu CRM bằng ngôn ngữ tự nhiên, chấm điểm Lead, tạo Support Ticket có xác nhận và theo dõi hiệu năng mô hình theo thời gian thực.

---

## Tính năng chính

- **Hybrid Intent Router & Multi-step Tool Calling:** Phân loại ý định bằng Structured JSON kết hợp guardrail nghiệp vụ; thực thi chuỗi tối đa 3 bước (`query_crm_db`, `search_policy`, `create_crm_ticket`, `create_lead`) cho các luồng phức hợp như kiểm tra bảo hành theo đơn (`DH001`) hoặc kiểm tra tồn kho → lên đơn/tạo Lead.
- **Safe Text-to-SQL:** Sinh truy vấn SQLite `SELECT`/`WITH` với schema & enum rõ ràng, kiểm soát chặt bằng trình phân tích từ vựng, `set_authorizer` theo allowlist cột, kết nối chỉ đọc (`?mode=ro`, `PRAGMA query_only=ON`), timeout 500 ms và giới hạn tối đa 20 dòng.
- **Multi-format RAG (`Qdrant`):** Lập chỉ mục và truy xuất ngữ nghĩa trên `.pdf` (có lớp văn bản), `.docx` (giữ nguyên cấu trúc bảng), `.md` và `.txt` với ngưỡng `rag_top_k=4` mặc định và bước tổng hợp câu trả lời tự nhiên kèm trích dẫn nguồn.
- **Human-in-the-loop Confirmation:** Mọi thao tác ghi CRM (`create_crm_ticket`, `create_lead`) đều trả về `pending_action` kèm bảng tóm tắt `preview_fields` tiếng Việt và chỉ ghi vào SQLite (cấp mã phiếu tuần tự `TK-016`, `TK-017`...) khi người dùng bấm **Xác nhận**.
- **RBAC 4 vai trò:** Phân quyền chi tiết theo JWT cho `Admin`, `Sales`, `Support` và `AI Engineer` trên cả API CRM lẫn công cụ AI và Execution Trace.
- **SSE Streaming & AI Monitoring:** Phản hồi streaming qua `POST /api/copilot/chat/stream` (`status` → `data` → `delta` → `done`) kèm Skeleton Loading, đo `TTFT (ms)`, theo dõi chi phí/latency P95 và tách biệt `user_feedback` với `hallucination_label`.

---

## Giao diện thực tế

### AI Copilot (SSE Streaming · Multi-step Bảo hành · Execution Trace)
![AI Copilot Multi-step Streaming](docs/screenshots/ai-copilot-multistep.png)
*Luồng kiểm tra bảo hành đơn hàng `DH001`: hiển thị bảng SQL, trích dẫn chính sách, thẻ Xác nhận tạo Ticket có cấu trúc và Execution Trace chi tiết (TTFT, Latency, Tokens, chi phí).*

### AI Monitoring (LLMOps Observability)
![AI Monitoring Overview](docs/screenshots/ai-monitoring.png)
*Bảng điều khiển theo dõi tổng số request, Avg/P95 Latency, tỷ lệ thành công, chi phí ước tính và phân bố công cụ theo từng provider.*

---

## Kiến trúc hệ thống

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite"] -->|JWT + SSE| API["FastAPI + RBAC"]
    API --> CRM["CRM / Monitoring / Settings"]
    API --> AG["Copilot Orchestrator"]
    AG --> RT["Hybrid Intent Router"]
    AG --> LLM["Multi-LLM Gateway (Cerebras / Groq / Gemini / OpenRouter / NVIDIA NIM / Mock)"]
    AG --> RAG["Policy RAG"]
    RAG --> Q[("Qdrant")]
    AG --> SQL["Safe Text-to-SQL (Read-only)"]
    AG --> WRITE["Human-in-the-loop Confirm"]
    CRM --> DB[("SQLite (10 bảng)")]
    SQL --> DB
    WRITE --> DB
```

**Tài liệu kỹ thuật chi tiết:**
- [Kiến trúc hệ thống & Luồng dữ liệu](docs/ARCHITECTURE.md)
- [Hướng dẫn Vận hành, Bảo mật & LLMOps](docs/DEPLOYMENT_AND_OPERATIONS.md)
- [Tài liệu REST API & SSE](docs/API_REFERENCE.md)
- [Báo cáo đánh giá tự động](docs/eval_report.md)

---

## Hướng dẫn chạy nhanh trong 3 bước

Yêu cầu **Python 3.11+** và **Node.js 22.12+**. Chạy các lệnh sau từ thư mục gốc trên PowerShell:

1. **Cài đặt phụ thuộc:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
   npm --prefix frontend ci
   ```

2. **Khởi tạo dữ liệu & khởi chạy:**
   - **Chế độ Offline / Mock** (seed 10 bảng SQLite + lập chỉ mục tài liệu vào Qdrant cục bộ):
     ```powershell
     .\scripts\dev.ps1 -Initialize -Mock
     ```
   - **Chế độ Live Multi-Provider:** Sao chép [`backend/.env.example`](backend/.env.example) thành `backend/.env`, điền API key của các provider (`CEREBRAS_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`) và chạy `.\scripts\dev.ps1`.

3. **Đăng nhập 1-click & trải nghiệm:**
   Truy cập [Giao diện React](http://127.0.0.1:5173) hoặc [Swagger UI](http://127.0.0.1:8000/docs), chọn đăng nhập nhanh với một trong 4 vai trò demo (`Admin`, `Sales`, `Support`, `AI Engineer`).

---

## Kiểm thử & Đánh giá

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -v
..\.venv\Scripts\python.exe scripts/run_eval.py
Pop-Location
npm --prefix frontend run lint
npm --prefix frontend run build
```

| Hạng mục kiểm thử | Kết quả |
| --- | --- |
| `pytest -v` (Unit & Integration) | **43/43 passed** (100%) |
| `scripts/run_eval.py` (Evaluation Suite) | **15/15 passed**, **0** bản ghi tự ý ghi trước xác nhận |
| `SSE Streaming TTFT` (Mock) | **~27.6 ms** (Total Latency **72.0 ms**) |
| `SSE Streaming TTFT` (Live `gemini-3.5-flash-lite`) | **659.8 – 3675.3 ms** (Total Latency **1049.4 – 4107.7 ms**) |
| Frontend `eslint` & `tsc && vite build` | **0 lỗi** |

---

## Giấy phép

Phát hành theo giấy phép [MIT License](LICENSE).
