# Kiến trúc Hệ thống & Luồng Dữ liệu — TechViet AI CRM Copilot

Tài liệu này mô tả kiến trúc 3 tầng, cơ chế điều phối đa bước (Multi-step Tool Calling), xác nhận Human-in-the-loop, giao thức SSE Streaming, lược đồ 10 bảng SQLite và ma trận phân quyền RBAC.

---

## 1. Kiến trúc 3 tầng

```mermaid
flowchart TB
    subgraph Presentation["Presentation Layer (React 19 + TypeScript + Vite)"]
        UI_COPILOT["Copilot.tsx + copilotStream.ts<br/>(SSE Streaming & Skeleton UI)"]
        UI_CRM["Crm.tsx + Dashboard.tsx<br/>(Customers, Leads & Deals, Orders, Products, Support Tickets)"]
        UI_OPS["Operations.tsx + Monitoring.tsx<br/>(Knowledge Base, Settings, AI Monitoring)"]
    end

    subgraph Application["Application Layer (FastAPI + Python 3.11)"]
        API["FastAPI Routers + /api/health<br/>(auth, crm, copilot, knowledge, monitoring, settings)"]
        AUTH["JWT HS256 & RBAC<br/>(auth.py)"]
        ORCH["Copilot Orchestrator<br/>(orchestrator.py · tối đa 3 bước/lượt)"]
        ROUTER["Hybrid Intent Router<br/>(intent.py · Structured JSON + Guardrail)"]
        GW["Multi-LLM Gateway<br/>(gateway.py · openai_compat.py · mock_provider.py)"]
        SQL["Safe Text-to-SQL<br/>(sql_service.py)"]
        RAG["RAG & Document Parser<br/>(rag_service.py · policy_answer.py · document_parser.py)"]
    end

    subgraph Storage["Domain & Storage Layer"]
        SQLITE[("SQLite (WAL, FK ON)<br/>10 bảng nghiệp vụ & LLMOps")]
        QDRANT[("Qdrant Vector Store<br/>Collection: techviet_crm_policy (1024-dim)")]
    end

    UI_COPILOT -->|POST /api/copilot/chat/stream (SSE)| API
    UI_CRM -->|REST + JWT| API
    UI_OPS -->|REST + JWT| API
    API --> AUTH
    API --> ORCH
    ORCH --> ROUTER
    ORCH --> GW
    ORCH --> SQL
    ORCH --> RAG
    SQL -->|Read-only URI mode=ro| SQLITE
    API -->|CRUD & Audit Logs| SQLITE
    RAG --> QDRANT
```

---

## 2. Cơ chế Multi-step Tool Calling & Human-in-the-loop

`Orchestrator.chat_events()` (`backend/app/services/orchestrator.py`) thực thi tối đa **3 bước công cụ** trong một lượt hội thoại trên 4 công cụ được khai báo:

| Công cụ | Schema đầu vào | Quyền thực thi | Mục đích |
| --- | --- | --- | --- |
| `query_crm_db` | `Query(natural_language_question)` | Tất cả vai trò | Sinh SQLite `SELECT`/`WITH` an toàn, trả tối đa 20 dòng |
| `search_policy` | `Search(query, top_k)` | Tất cả vai trò | Truy xuất Qdrant (`rag_top_k=4` mặc định), trả `citations` |
| `create_crm_ticket` | `Ticket(...)` | `Admin`, `Support` | Chuẩn bị phiếu hỗ trợ (`pending_action`) |
| `create_lead` | `Lead(...)` | `Admin`, `Sales` | Chuẩn bị Lead (`pending_action`) kèm `Lead Score` & `tier` (`Hot`/`Warm`/`Cold`) |

### Hai luồng Multi-step nghiệp vụ chính

1. **Luồng Bảo hành theo đơn (`multi_step_warranty`):**
   - **Bước 1 (`query_crm_db`):** Truy vấn thông tin đơn hàng (`orders`, `order_items`, `products`) theo mã đơn (`DH001`, ...).
   - **Bước 2 (`search_policy`):** Tự động lấy tên sản phẩm từ Bước 1 để truy vấn đúng chính sách bảo hành (`"chính sách bảo hành điều kiện bảo hành lỗi màn hình <product_name>"`).
   - **Bước 3 (`create_crm_ticket`):** Kiểm tra điều kiện trong Python (`warranty_order_info`): `orders.status != 'cancelled'` và `ngày_hiện_tại <= orders.created_at + products.warranty_months`. Nếu còn hạn, tự động gắn `customer_id`, sinh `subject` và `description` có cấu trúc từ bằng chứng đơn hàng rồi tạo `pending_action`. Nếu hết hạn hoặc đơn đã hủy, dừng lại không tạo ticket.

2. **Luồng Kiểm tra tồn kho → Tạo Lead (`multi_step_inventory_lead`):**
   - **Bước 1 (`query_crm_db`):** Tìm sản phẩm theo từ khóa trong `products` để lấy `stock_qty` và `price_vnd`.
   - **Bước 2 (`create_lead`):** Nếu có sản phẩm `stock_qty > 0` (`inventory_context`), trích xuất `contact_name` và `contact_info` (email hoặc SĐT 9–12 chữ số) qua `extract_lead_contact()`. Nếu kết quả SQL thiếu `price_vnd`, backend tự truy vấn bổ sung từ `products` theo `id` hoặc `name` để tính đúng `estimated_value` và `Lead Score`. Nếu `stock_qty = 0` hoặc thiếu thông tin liên hệ, dừng lại và phản hồi rõ cho người dùng.

### Cơ chế Human-in-the-loop (`pending_action`)
- Khi `confirm_write=True` (mặc định) hoặc ở luồng `multi_step_warranty`, các thao tác ghi CRM (`create_crm_ticket`, `create_lead`) **không ghi ngay vào SQLite**.
- Backend trả về `pending_action` gồm `action_id`, `tool`, `arguments` và mảng `preview_fields` (Tiêu đề, Khách hàng / Mã đơn, Danh mục, Mức độ ưu tiên, Mô tả tóm tắt / Lead Score).
- Giao diện `Copilot.tsx` hiển thị thẻ **Xác nhận tạo Ticket** hoặc **Xác nhận tạo Lead** kèm 2 nút **Xác nhận** / **Hủy bỏ**.
- Chỉ khi người dùng bấm **Xác nhận** (`POST /api/copilot/confirm-action` với `confirmed: true`), `execute_write()` mới ghi vào SQLite, cấp mã phiếu tuần tự (`TK-016`, `TK-017`...) hoặc `Lead #id`, và hiển thị nút điều hướng nhanh sang **Support Tickets** / **Leads & Deals**.

---

## 3. Giao thức SSE Streaming (`POST /api/copilot/chat/stream`)

```mermaid
sequenceDiagram
    autonumber
    participant UI as Copilot.tsx (AbortController)
    participant API as FastAPI /api/copilot/chat/stream
    participant ORCH as Orchestrator & Gateway

    UI->>API: POST /chat/stream (message, conversation_id, provider_override)
    API-->>UI: event: status {"stage": "routing", "label": "Đang phân tích yêu cầu..."}
    ORCH->>ORCH: Hybrid Intent Router (tối đa 2 lượt lịch sử gần nhất)
    API-->>UI: event: status {"stage": "tool", "tool": "...", "label": "..."}
    ORCH->>ORCH: Thực thi tool (SQL / RAG / Pending Action)
    API-->>UI: event: data {"sql_table" | "citations" | "pending_action"}
    API-->>UI: event: status {"stage": "synthesizing", "label": "Đang tổng hợp câu trả lời..."}
    loop Stream từng chunk văn bản
        ORCH-->>API: token chunk
        API-->>UI: event: delta {"text": "..."}
    end
    Note over UI: Chunk delta đầu tiên ẩn Skeleton & ghi nhận ttft_ms
    API-->>UI: event: done {"log_id", "conversation_id", "message_id", "tool_trace", "metrics": {"latency_ms", "ttft_ms"}}
```

---

## 4. Lược đồ 10 bảng SQLite

```mermaid
erDiagram
    users ||--o{ conversations : owns
    users ||--o{ tickets : assigned_to
    users ||--o{ leads : assigned_to
    users ||--o{ chat_logs : triggers
    customers ||--o{ orders : places
    customers ||--o{ tickets : files
    customers ||--o{ leads : links
    customers ||--o{ conversations : context
    orders ||--o{ order_items : contains
    products ||--o{ order_items : referenced_in
    conversations ||--o{ messages : has
    conversations ||--o{ chat_logs : logs
    messages ||--o| chat_logs : audited_by
```

- **Nhóm CRM (5 bảng):** `users`, `customers`, `products`, `orders`, `order_items`.
- **Nhóm Hỗ trợ & Kinh doanh (2 bảng):** `tickets` (mã tuần tự `TK-001`...), `leads` (`lead_score` 0–100, `tier`, `stage`).
- **Nhóm Copilot & LLMOps (3 bảng):** `conversations`, `messages` (`metadata_json`), `chat_logs` (`trace_id`, `steps_json`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `user_feedback`, `hallucination_label`).

---

## 5. Ma trận phân quyền RBAC (4 vai trò)

| Tài nguyên / Chức năng | Admin | Sales | Support | AI Engineer |
| --- | :---: | :---: | :---: | :---: |
| `Dashboard` & `AI Copilot` (chat, stream) | Đầy đủ | Đầy đủ | Đầy đủ | Đầy đủ |
| `Customers` | Xem / Tạo / Sửa / Xóa | Xem / Tạo / Sửa / Xóa | Chỉ xem | Không |
| `Orders` | Xem / Sửa / Xóa | Xem / Sửa `status`, `payment_status` | Chỉ xem | Không |
| `Products` | Xem / Tạo / Sửa / Xóa | Chỉ xem | Chỉ xem | Không |
| `Leads & Deals` (+ AI `create_lead`) | Xem / Tạo / Sửa / Xóa | Xem / Tạo / Sửa / Xóa | Không | Không |
| `Support Tickets` (+ AI `create_crm_ticket`) | Xem / Tạo / Sửa / Xóa | Không | Xem / Tạo / Sửa / Xóa | Không |
| `Knowledge Base` & `AI Monitoring` (Logs, Eval) | Đầy đủ | Chỉ gửi `feedback` | Chỉ gửi `feedback` | Đầy đủ |
| `Execution Trace` (SQL thô, tokens, attempts) | Xem đầy đủ | Ẩn | Ẩn | Xem đầy đủ |
| `Settings` (Provider, Top-K, Confirm Write) | Đầy đủ | Không | Không | Không |
