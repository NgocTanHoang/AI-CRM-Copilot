# Tài liệu REST API & SSE — TechViet AI CRM Copilot

Tất cả các endpoint nghiệp vụ (trừ `/api/health` và `/api/auth/*`) yêu cầu header `Authorization: Bearer <access_token>` (JWT HS256, thời hạn 8 giờ).

---

## 1. Hệ thống & Xác thực (`/api/health`, `/api/auth`)

| Method | Endpoint | Quyền | Mô tả |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Công khai | Kiểm tra kết nối SQLite và Qdrant (`{"status": "ok" \| "degraded", "sqlite": true, "qdrant": true}`) |
| `POST` | `/api/auth/demo-login` | Công khai (khi `DEMO_LOGIN=true`) | Đăng nhập nhanh theo vai trò `admin`, `sales`, `support`, `ai_engineer` |
| `POST` | `/api/auth/login` | Công khai | Đăng nhập bằng `username` và `password` |

**Ví dụ `POST /api/auth/demo-login`:**
```json
{ "role": "admin" }
```
**Phản hồi:**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "user": { "id": 1, "username": "admin", "full_name": "Admin", "role": "admin" }
}
```

---

## 2. Quản lý CRM (`/api/crm`)

Tài nguyên hợp lệ (`{resource}`): `customers`, `products`, `orders`, `tickets`, `leads`.

| Method | Endpoint | Quyền | Mô tả |
| --- | --- | --- | --- |
| `GET` | `/api/crm/dashboard` | Tất cả vai trò đã đăng nhập | Thống kê KPIs, doanh thu theo tháng, trạng thái ticket, đơn gần đây |
| `GET` | `/api/crm/{resource}?limit=100` | Theo `CRM_ROLES` (tối đa 500) | Lấy danh sách bản ghi sắp xếp mới nhất |
| `GET` | `/api/crm/{resource}/{ident}` | Theo `CRM_ROLES` | Chi tiết bản ghi (kèm `order_items` cho `orders`, `customer` cho `orders`/`tickets`) |
| `POST` | `/api/crm/customers/{ident}/summary` | `admin`, `sales`, `support` | Gọi LLM tóm tắt hồ sơ khách hàng từ dữ liệu tổng hợp (không gửi PII) |
| `POST` | `/api/crm/{resource}` | Theo `CRM_ROLES` (mã `201`) | Tạo mới bản ghi (`tickets` tự cấp `TK-xxx`) |
| `PATCH` / `PUT` | `/api/crm/{resource}/{ident}` | Theo `CRM_ROLES` | Cập nhật bản ghi (`sales` chỉ được sửa `status`, `payment_status` trên `orders`) |
| `DELETE` | `/api/crm/{resource}/{ident}` | Theo `CRM_ROLES` (mã `204`) | Xóa bản ghi |

---

## 3. AI Copilot & SSE Streaming (`/api/copilot`)

| Method | Endpoint | Quyền | Mô tả |
| --- | --- | --- | --- |
| `POST` | `/api/copilot/chat` | Tất cả vai trò | Gửi tin nhắn đồng bộ, trả JSON kết quả đầy đủ |
| `POST` | `/api/copilot/chat/stream` | Tất cả vai trò | Gửi tin nhắn qua `text/event-stream` (SSE) |
| `GET` | `/api/copilot/conversations` | Chủ sở hữu hội thoại | Danh sách hội thoại của người dùng hiện tại |
| `GET` | `/api/copilot/conversations/{ident}` | Chủ sở hữu hội thoại | Lịch sử tin nhắn + metadata + feedback |
| `POST` | `/api/copilot/confirm-action` | Chủ sở hữu + quyền ghi tool | Xác nhận hoặc hủy bỏ `pending_action` |

### Payload `POST /api/copilot/chat` & `POST /api/copilot/chat/stream`
```json
{
  "message": "Kiểm tra đơn hàng DH001 còn bảo hành không, nếu còn hãy tạo yêu cầu sửa chữa màn hình.",
  "conversation_id": null,
  "provider_override": null
}
```

### Cấu trúc các SSE Events (`/api/copilot/chat/stream`)
Header phản hồi: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

1. **`event: status`** — Trạng thái tiến trình theo từng pha:
   ```json
   {"stage": "routing", "label": "Đang phân tích yêu cầu..."}
   {"stage": "tool", "tool": "query_crm_db", "label": "Đang kiểm tra điều kiện bảo hành..."}
   {"stage": "synthesizing", "label": "Đang tổng hợp câu trả lời..."}
   ```
2. **`event: data`** — Dữ liệu cấu trúc gửi ngay khi tool hoàn tất (trước khi stream chữ):
   ```json
   {"sql_table": {"columns": ["..."], "rows": [["..."]], "row_count": 1, "execution_ms": 2.4, "truncated": false}}
   {"citations": [{"source_file": "chinh_sach_bao_hanh.md", "chunk_index": 0, "content": "...", "similarity_score": 0.301}]}
   {"pending_action": {"action_id": "...", "tool": "create_crm_ticket", "arguments": {...}, "preview_fields": [{"label": "Tiêu đề", "value": "..."}]}}
   ```
3. **`event: delta`** — Từng chunk văn bản trả lời từ LLM (event đầu tiên dùng để tính `ttft_ms`):
   ```json
   {"text": "Đơn hàng DH001 "}
   ```
4. **`event: done`** — Kết thúc luồng, trả metadata đầy đủ (`tool_trace` chỉ có với `admin` và `ai_engineer`):
   ```json
   {
     "id": 12,
     "message_id": 12,
     "log_id": 63,
     "conversation_id": 5,
     "intent": "create_crm_ticket",
     "answer": "...",
     "trace_id": "...",
     "metrics": {"latency_ms": 1049.4, "ttft_ms": 659.8}
   }
   ```
5. **`event: error`** — Thông báo lỗi an toàn nếu luồng gián đoạn (`{"message": "..."}`).

### Payload `POST /api/copilot/confirm-action`
```json
{ "action_id": "<action_id>", "confirmed": true }
```
**Phản hồi:** `{"status": "confirmed", "result": {"id": 16, "ticket_code": "TK-016"}}` (hoặc `{"id": 11, "lead_score": 60, "tier": "Warm", ...}`).

---

## 4. Knowledge Base (`/api/knowledge`) — Yêu cầu `admin` hoặc `ai_engineer`

| Method | Endpoint | Mô tả |
| --- | --- | --- |
| `GET` | `/api/knowledge/documents` | Liệt kê tài liệu đã lập chỉ mục cùng số lượng chunk |
| `POST` | `/api/knowledge/upload` | Tải lên `multipart/form-data` (`file`: `.txt`, `.md`, `.pdf`, `.docx`, tối đa 10 MB) |
| `POST` | `/api/knowledge/playground` | Tìm kiếm thử nghiệm (`{"query": "...", "top_k": 4}`) |
| `GET` | `/api/knowledge/documents/{name}/chunks` | Xem danh sách chunk của một tài liệu |
| `POST` | `/api/knowledge/documents/{name}/reindex` | Lập chỉ mục lại tài liệu từ đĩa |
| `DELETE` | `/api/knowledge/documents/{name}` | Xóa tài liệu khỏi Qdrant và đĩa (`204`) |

---

## 5. AI Monitoring (`/api/monitoring`)

| Method | Endpoint | Quyền | Mô tả |
| --- | --- | --- | --- |
| `GET` | `/api/monitoring/overview` | `admin`, `ai_engineer` | Tổng hợp KPIs, volume theo ngày/provider, phân bố tool, so sánh provider |
| `GET` | `/api/monitoring/provider-comparison` | `admin`, `ai_engineer` | Bảng so sánh latency, success rate và chi phí theo provider |
| `GET` | `/api/monitoring/logs` | `admin`, `ai_engineer` | Lọc logs theo `provider`, `tool`, `status`, `flagged`, `limit` |
| `GET` | `/api/monitoring/logs/{ident}` | `admin`, `ai_engineer` | Chi tiết trace theo `id` hoặc `trace_id` |
| `POST` | `/api/monitoring/feedback` | Chủ sở hữu lượt chat | Gửi phản hồi người dùng (`log_id`, `user_feedback: 1 \| -1`, `feedback_note`) |
| `POST` | `/api/monitoring/evaluate` | `admin`, `ai_engineer` | Gắn nhãn đánh giá (`log_id`, `hallucination_label: "grounded" \| "hallucinated"`, `feedback_note`) |

---

## 6. Runtime Settings (`/api/settings`) — Yêu cầu `admin`

| Method | Endpoint | Mô tả |
| --- | --- | --- |
| `GET` | `/api/settings` | Đọc cấu hình runtime hiện tại và cờ trạng thái API key của từng provider (không lộ secret) |
| `PUT` | `/api/settings` | Cập nhật `default_provider`, `temperature`, `rag_top_k`, `max_output_tokens`, `auto_fallback`, `confirm_write` |

---

## 7. Quy ước mã lỗi HTTP

- `400`: Tệp `.doc` cũ không hỗ trợ.
- `401`: Thiếu hoặc sai JWT / thông tin đăng nhập.
- `403`: Vai trò hiện tại không có quyền thực hiện thao tác.
- `404`: Không tìm thấy bản ghi, hội thoại, tài liệu hoặc `pending_action`.
- `409`: Trùng tên tài liệu hoặc vi phạm ràng buộc khóa ngoại / dữ liệu duy nhất.
- `413`: Tệp tải lên vượt quá 10 MB.
- `422`: Dữ liệu đầu vào sai schema Pydantic hoặc PDF scan không có lớp văn bản.
