# PROJECT SPECIFICATION: AI CRM COPILOT
**Tên đầy đủ:** AI CRM Copilot – Intelligent Customer Relationship Management Assistant with Multi-LLM Tool Calling, RAG, RBAC and Observability.
**Ngữ cảnh nghiệp vụ:** Doanh nghiệp bán lẻ laptop, điện thoại và linh kiện điện tử (TechViet Retail).

---

## 1. NGUYÊN TẮC KIẾN TRÚC BẮT BUỘC
1. **Tách biệt 3 tầng ở Backend:**
   - **Presentation (`app/api/`):** Chỉ nhận request, kiểm tra auth/RBAC, validate Pydantic schema, gọi Service và trả response. Không viết logic nghiệp vụ hay truy vấn SQL trực tiếp trong router.
   - **Application / AI Orchestration (`app/services/`, `app/llm/`):** Điều phối Intent Router, Multi-step Tool Calling, gọi LLM Gateway, ghi Observability log.
   - **Domain / Data (`app/db/`, `app/domain/`):** Quy tắc nghiệp vụ tất định (Lead Scoring, SQL Guardrails, RBAC rules) và truy vấn SQLite / ChromaDB.
2. **Tách biệt rạch ròi không gian User và Engineer:**
   - Mọi thao tác nghiệp vụ (Dashboard, AI Copilot, Customers, Leads, Orders, Products, Tickets) phải sạch sẽ, tập trung vào kết quả kinh doanh.
   - Mọi chi tiết kỹ thuật (Execution Trace, Prompt/Model comparison, RAG Chunking/Playground, Evaluation, Runtime Settings) nằm gọn trong nhóm **AI Management & System** (hoặc panel thu gọn có kiểm soát quyền).
3. **Runtime Settings phải có hiệu lực tức thì:** Mọi thay đổi từ `PUT /api/settings` (default provider, temperature, top_k, auto_fallback, confirm_write) phải được đọc động ở mỗi lượt chạy AI, tuyệt đối không cache cứng lúc khởi động app.

---

## 2. TECH STACK
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, PyJWT, `sqlite3` (không dùng ORM nặng), `chromadb`, `pypdf`, `python-docx`, `pytest`, `httpx`.
- **LLM Integration:** Chỉ dùng `openai` Python SDK chính thức với `base_url` động qua **Adapter Pattern (`BaseLLMProvider`)**, hỗ trợ chuỗi provider miễn phí: **Groq -> Cerebras -> OpenRouter -> NVIDIA NIM -> Mock** (và sẵn sàng cắm key OpenAI/Gemini thật chỉ bằng đổi `.env`).
- **Frontend:** React 18+, Vite, TypeScript, Tailwind CSS, `lucide-react`, `recharts`, `react-router-dom`, `axios`.
- **Thẩm mỹ UI:** Phong cách tối giản doanh nghiệp (tham khảo Linear, Attio CRM, Langfuse). Nền sáng trung tính (`zinc/slate`), viền mảnh 1px, khoảng trắng thoáng, phân cấp typography rõ ràng. Không dùng gradient lòe loẹt, không đổ bóng dày, không lạm dụng icon trang trí.

---

## 3. CƠ SỞ DỮ LIỆU (10 BẢNG SQLITE — `data/crm.db`)
Viết `scripts/seed_db.py` tạo đủ 10 bảng có khóa ngoại rõ ràng và nạp dữ liệu tiếng Việt thực tế (đủ 6 tháng lịch sử):
1. `users`: `id`, `username`, `full_name`, `email`, `role` (`admin` | `sales` | `support` | `ai_engineer`), `password_hash`, `created_at`. (Seed 4 tài khoản demo tương ứng 4 role).
2. `customers`: `id`, `full_name`, `email`, `phone`, `company`, `tier` (`Standard` | `VIP` | `Enterprise`), `created_at`. (Seed 20 khách hàng).
3. `products`: `id`, `sku`, `name`, `category` (`Laptop` | `Smartphone` | `Accessory`), `price_vnd`, `stock_qty`, `warranty_months`, `status` (`active` | `discontinued`). (Seed 20 sản phẩm).
4. `orders`: `id`, `order_code` (VD: `DH001`), `customer_id` (FK), `total_amount`, `status` (`pending` | `shipping` | `completed` | `cancelled`), `payment_status` (`paid` | `unpaid` | `refunded`), `created_at`. (Seed 50 đơn hàng).
5. `order_items`: `id`, `order_id` (FK), `product_id` (FK), `quantity`, `unit_price`.
6. `leads`: `id`, `customer_id` (FK nullable), `contact_name`, `contact_info`, `company`, `need_summary`, `estimated_value`, `lead_score` (0–100), `score_breakdown_json`, `tier` (`Cold` | `Warm` | `Hot`), `stage` (`New` | `Qualified` | `Proposal` | `Won` | `Lost`), `assigned_to` (FK `users.id`), `created_by_ai` (0/1), `created_at`. (Seed 10 leads trải đều 5 stage).
7. `tickets`: `id`, `ticket_code` (VD: `TK-001`), `customer_id` (FK nullable), `subject`, `description`, `category` (`warranty_repair` | `delivery` | `refund` | `general`), `sentiment` (`positive` | `neutral` | `negative`), `priority` (`low` | `medium` | `high` | `urgent`), `status` (`open` | `in_progress` | `resolved`), `assigned_department`, `assigned_to` (FK `users.id`), `created_by_ai` (0/1), `created_at`. (Seed 15 tickets).
8. `conversations`: `id`, `user_id` (FK), `customer_id` (FK nullable), `title`, `created_at`, `updated_at`.
9. `messages`: `id`, `conversation_id` (FK), `role` (`user` | `assistant`), `content`, `metadata_json` (chứa sql_table, citations, pending_action, trace_summary), `created_at`.
10. `chat_logs`: `id`, `trace_id`, `conversation_id`, `message_id` (FK), `user_id`, `user_query`, `intent`, `provider`, `model_name`, `steps_json` (lưu từng bước trong multi-step tool calling), `tool_called`, `tool_execution_ms`, `retrieval_score`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `status` (`success` | `error`), `error_message`, `user_feedback` (`NULL` | `1` | `-1`), `hallucination_label` (`NULL` | `grounded` | `hallucinated`), `feedback_note`, `created_at`. (Seed sẵn 30 bản ghi đa dạng provider/tool để AI Monitoring có biểu đồ ngay).

Đồng thời tạo 4 tài liệu tiếng Việt trong `data/knowledge/`:
- `chinh_sach_bao_hanh.md` (quy định thời hạn theo nhóm sản phẩm, điều kiện bảo hành, từ chối bảo hành).
- `chinh_sach_doi_tra.md` (đổi mới 7 ngày lỗi NSX, điều kiện chứng từ, phí khấu hao).
- `chinh_sach_giao_hang_thanh_toan.md` (nội thành, liên tỉnh, trả góp 0%).
- `chinh_sach_khach_hang_b2b_vip.md` (chiết khấu theo số lượng, quy trình báo giá doanh nghiệp).

---

## 4. MA TRẬN PHÂN QUYỀN (RBAC — ÁP DỤNG CẢ API VÀ UI)
Xác thực bằng JWT Bearer Token. Tạo FastAPI dependency `require_roles([...])` kiểm tra trên mọi endpoint và giới hạn luôn quyền gọi tool của AI Copilot theo role đang đăng nhập:

| Module / API Group | Admin | Sales | Support | AI Engineer |
|---|---|---|---|---|
| `/dashboard` & KPI API | Đọc | Đọc | Đọc | Đọc |
| `/copilot` & Chat API | Đầy đủ | Đầy đủ (SQL + RAG + Lead) | Đầy đủ (SQL + RAG + Ticket) | Đầy đủ + xem full Trace |
| `/customers` & API | CRUD | CRUD | Đọc | Chặn (403) |
| `/leads` & API | CRUD | CRUD | Chặn (403) | Chặn (403) |
| `/orders` & API | CRUD | Đọc/Cập nhật | Đọc | Chặn (403) |
| `/products` & API | CRUD | Đọc | Đọc | Chặn (403) |
| `/tickets` & API | CRUD | Chặn (403) | CRUD | Chặn (403) |
| `/knowledge` & RAG API | CRUD + Playground | Chặn (403) | Chặn (403) | CRUD + Playground |
| `/monitoring` & Eval API | Đọc + Eval | Chặn (403) | Chặn (403) | Đọc + Eval |
| `/settings` & Config API | Đọc/Sửa | Chặn (403) | Chặn (403) | Chặn (403) |

---

## 5. LUỒNG XỬ LÝ AI ORCHESTRATION & MULTI-STEP TOOL CALLING
### 5.1. LLM Gateway (`app/llm/`)
- Interface `BaseLLMProvider` với method `chat_completion(messages, tools=None, response_format=None, temperature=0.2, max_tokens=2048)`.
- `OpenAICompatibleAdapter`: đọc cấu hình từng provider (`groq`, `cerebras`, `openrouter`, `nvidia_nim`, `openai`) từ `.env`.
- `MockProvider`: mô phỏng thông minh cả 4 nhánh tool và multi-step loop dựa trên từ khóa tiếng Việt để toàn bộ hệ thống và `pytest` chạy được 100% không cần API key.
- `LLMGateway`:
  - Hỗ trợ `provider_override` từ UI hoặc chạy theo `default_provider` trong runtime settings.
  - Khi `auto_fallback=True`: tự động chuyển sang provider kế tiếp nếu gặp timeout, 429, 5xx hoặc thiếu key.
  - Làm sạch JSON (strip markdown code fence) + validate Pydantic; retry tối đa 1 lần nếu output sai schema.
  - Tính `estimated_cost_usd` dựa trên bảng giá tham chiếu trong `config.py`.

### 5.2. 4 Công cụ (Tools) & Quy tắc An toàn
1. **`search_policy(query: str, top_k: int)` (RAG Service):**
   - Tìm kiếm trên ChromaDB, trả về danh sách chunk gồm `{source_file, chunk_index, content, similarity_score}`.
   - Prompt bắt buộc trích dẫn đúng tên tài liệu; nếu điểm tương đồng thấp hoặc không có thông tin thì từ chối lịch sự (abstention).
2. **`query_crm_db(natural_language_question: str)` (SQL Service):**
   - Sinh câu lệnh SQLite `SELECT` dựa trên schema rút gọn của các bảng nghiệp vụ (chặn truy vấn vào `users.password_hash` và `chat_logs`).
   - **SQL Guardrails bắt buộc:**
     - Chỉ chấp nhận câu lệnh bắt đầu bằng `SELECT` hoặc `WITH`.
     - Chặn mọi từ khóa ghi/hệ thống (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `ATTACH`, `DETACH`, `PRAGMA`, `VACUUM`, `REPLACE`) và chặn nhiều câu lệnh nối bằng `;`.
     - Thực thi trên kết nối SQLite mở riêng ở chế độ chỉ đọc: `file:data/crm.db?mode=ro` (`uri=True`) kèm `PRAGMA query_only = ON`.
     - Tự động gắn `LIMIT 20` nếu câu SQL thiếu giới hạn.
     - Nếu lỗi cú pháp SQLite, tự động gọi LLM sửa SQL tối đa 1 lần.
   - Trả về `{sql, columns, rows, row_count, execution_ms}`.
3. **`create_crm_ticket(customer_name, customer_id?, subject, description, category, sentiment, priority, assigned_department)`:**
   - Validate nghiêm ngặt bằng Pydantic.
   - Nếu `confirm_write=True` trong settings: chưa ghi DB ngay, trả về `pending_action` để UI hiển thị thẻ xác nhận (Confirm / Cancel). Chỉ ghi DB khi user gọi `POST /api/copilot/confirm-action`.
4. **`create_lead(contact_name, contact_info, company, need_summary, estimated_value, has_clear_need: bool, has_defined_budget: bool, has_specific_timeline: bool)`:**
   - **Lead Scoring tất định bằng Python (không để LLM tự bịa điểm):**
     - Nhu cầu rõ ràng: 30đ
     - Ngân sách xác định: 25đ
     - Thời gian mua cụ thể: 20đ
     - Giá trị giao dịch dự kiến: >= 500 triệu (25đ), 100–500 triệu (20đ), 30–100 triệu (12đ), < 30 triệu (5đ).
   - Tự phân loại `Hot` (>= 75), `Warm` (45–74), `Cold` (< 45), trả về `score_breakdown_json`.
   - Áp dụng cơ chế `confirm_write` tương tự `create_crm_ticket`.

### 5.3. Vòng lặp Multi-Step Tool Calling (`app/services/orchestrator.py`)
- Cho phép vòng lặp tối đa **3 bước (max_steps = 3)** trong một lượt hỏi của người dùng.
- **Ví dụ luồng chuẩn phải hỗ trợ:** *"Kiểm tra đơn hàng DH001 còn bảo hành không, nếu còn hãy tạo yêu cầu sửa chữa màn hình."*
  - Bước 1: Gọi `query_crm_db` kiểm tra ngày mua và sản phẩm của đơn `DH001`.
  - Bước 2: Gọi `search_policy` kiểm tra thời hạn bảo hành cho dòng sản phẩm đó.
  - Bước 3: Đối chiếu điều kiện -> nếu hợp lệ, gọi `create_crm_ticket` (hoặc trả `pending_action` chờ xác nhận).
- Ghi toàn bộ mảng `steps_json` (từng bước gọi tool, thời gian từng bước, input/output) vào `chat_logs` kèm `trace_id`.

---

## 6. ĐẶC TẢ 10 GIAO DIỆN FRONTEND (REACT + VITE + TS)
Bố cục Enterprise Admin: Sidebar trái cố định chia 3 nhóm (`WORKSPACE`, `CRM MANAGEMENT`, `AI MANAGEMENT`, `SYSTEM`), Header trên cùng hiển thị tên trang, role hiện tại và nút chuyển nhanh tài khoản.

1. **Login (`/login`):** Form đăng nhập + 4 nút đăng nhập nhanh 1-click (`Admin`, `Sales`, `Support`, `AI Engineer`) để demo RBAC ngay lập tức.
2. **Dashboard (`/dashboard`):** 4 KPI cards (Total Revenue, Customers, Active Leads, Open Tickets), biểu đồ doanh thu theo tháng (Recharts), thống kê ticket theo trạng thái, danh sách đơn hàng gần đây và luồng hoạt động AI gần đây.
3. **AI Copilot (`/copilot`) — Bố cục 3 cột:**
   - Cột trái: Danh sách hội thoại cũ + nút `+ New chat`.
   - Cột giữa: Bộ chọn Provider (`Auto`, `Groq`, `Cerebras`, `OpenRouter`, `NIM`, `Mock`), luồng chat hiển thị Markdown, bảng dữ liệu khi có kết quả SQL, thẻ trích dẫn nguồn khi có RAG, thẻ Confirm/Cancel cho `pending_action`, nút Like/Dislike dưới mỗi câu trả lời.
   - Cột phải (**Execution Trace**): Hiển thị `trace_id`, `Intent`, danh sách các bước multi-step tool đã chạy, câu SQL sinh ra / chunk RAG kèm điểm tương đồng, `Latency`, `Tokens`, `Estimated Cost`.
4. **Customers (`/customers`, `/customers/:id`):** Bảng khách hàng có tìm kiếm, lọc theo `tier`, nút thêm/sửa; trang chi tiết hiển thị hồ sơ, tổng chi tiêu, lịch sử đơn hàng, ticket, lead và nút **AI Customer Summary**.
5. **Leads & Deals (`/leads`, `/leads/:id`):** Kanban Board 5 cột (`New`, `Qualified`, `Proposal`, `Won`, `Lost`), card hiển thị công ty, giá trị dự kiến, `Lead Score` (badge Hot/Warm/Cold), cho phép chuyển cột; trang/drawer chi tiết hiển thị bảng điểm `score_breakdown_json`.
6. **Orders (`/orders`, `/orders/:id`):** Bảng đơn hàng, lọc theo trạng thái và mã đơn, xem chi tiết `order_items` và thông tin khách hàng.
7. **Products (`/products`, `/products/:id`):** Bảng sản phẩm (SKU, tên, danh mục, giá, tồn kho, bảo hành, trạng thái), tìm kiếm và cập nhật tồn kho cơ bản.
8. **Support Tickets (`/tickets`, `/tickets/:id`):** 4 thẻ đếm (`Open`, `In Progress`, `Resolved`, `Urgent`), bảng ticket có badge `Created by AI`, `Sentiment`, `Priority`, cho phép đổi trạng thái và xem chi tiết.
9. **Knowledge Base (`/knowledge`):**
   - Tab **Documents:** Upload `.pdf`, `.docx`, `.txt`, `.md`; xem trạng thái indexing, số chunks; drawer xem chi tiết từng chunk; nút Re-index và Delete.
   - Tab **Semantic Search Playground:** Nhập câu hỏi test trực tiếp truy xuất ChromaDB, hiển thị top-k chunks kèm `similarity_score` và tên nguồn.
10. **AI Monitoring (`/monitoring`) — 4 tab:**
    - `Overview`: 4 KPI cards (Requests, Avg/P95 Latency, Success Rate, Estimated Cost), biểu đồ đường Request Volume theo ngày/provider, biểu đồ tròn Tool Distribution.
    - `Execution Logs`: Bảng log có lọc theo Provider, Tool, Status, Feedback; nhấn vào 1 dòng mở Drawer xem full `steps_json` trace.
    - `Provider Comparison`: Bảng so sánh trực diện các provider (Requests, Avg Latency, Success Rate, Cost).
    - `Evaluation`: Danh sách các lượt cần rà soát (đặc biệt các lượt bị user Dislike), cho phép AI Engineer gán nhãn `grounded` hoặc `hallucinated` kèm ghi chú (tách biệt hoàn toàn với `user_feedback`).
11. **Settings (`/settings`):** Kết nối thật tới `GET/PUT /api/settings`: Default Provider, Temperature, RAG Top-K, Max Output Tokens, Toggle Auto Fallback, Toggle Require Confirmation for CRM Write Actions. Hiển thị trạng thái kết nối provider (configured / not configured), tuyệt đối không trả API key xuống frontend.

---

## 7. TIÊU CHÍ NGHIỆM THU & KIỂM THỬ
1. **Backend tests (`pytest -v`):** Phủ tối thiểu 5 bộ test: SQL Guardrails (chặn mọi lệnh ghi và injection), RBAC (kiểm tra 403 đúng ma trận 4 role), Multi-step Tool Calling & Lead Scoring, LLM Gateway Fallback, Observability & Settings runtime persistence. Toàn bộ pass ở chế độ Mock.
2. **Evaluation Script (`backend/scripts/run_eval.py`):** Chạy trên bộ 15 câu hỏi mẫu (`backend/data/eval_dataset.json`) gồm Policy RAG, Text-to-SQL, Ticket, Lead, Multi-step và SQL Injection; xuất báo cáo `docs/eval_report.md`.
3. **Frontend build:** `npm run build` và `npm run lint` không lỗi.
4. **Script chạy nhanh:** `scripts/dev.ps1` (Windows) và `scripts/dev.sh` (Linux/Mac) bật đồng thời Backend (`:8000`) và Frontend (`:5173`).
5. **README.md:** Tiếng Việt, có Mermaid architecture diagram, hướng dẫn chạy 3 bước (Mock & Live API miễn phí), và bảng kết quả test/eval.