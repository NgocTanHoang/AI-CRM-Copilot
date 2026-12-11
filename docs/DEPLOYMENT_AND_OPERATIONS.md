# Hướng dẫn Vận hành, Bảo mật & LLMOps

Tài liệu này hướng dẫn cấu hình môi trường (`.env`), thiết lập Qdrant và Knowledge Base, các lớp bảo vệ Text-to-SQL / Prompt Injection và quy trình giám sát chất lượng AI Monitoring.

---

## 1. Cấu hình `.env` (Offline/Mock & Live Multi-Provider)

Sao chép tệp mẫu [`backend/.env.example`](../backend/.env.example) thành `backend/.env`.

### Chế độ Offline / Mock (không cần API key)
```env
PRIMARY_PROVIDER=mock
DEMO_LOGIN=true
LLM_PROVIDER_CHAIN=mock
```

### Chế độ Live Multi-Provider tối ưu tốc độ (TTFT thấp)
Ưu tiên các provider suy luận tốc độ cao (`cerebras`, `groq`, `gemini`) ở đầu chuỗi và đẩy `nvidia_nim` xuống làm dự phòng cuối trước `mock`:
```env
PRIMARY_PROVIDER=cerebras
LLM_PROVIDER_CHAIN=cerebras,groq,gemini,nvidia_nim,mock
LLM_TTFT_TIMEOUT_SECONDS=12.0

CEREBRAS_API_KEY=<your-key>
GROQ_API_KEY=<your-key>
GEMINI_API_KEY=<your-key>
NVIDIA_API_KEY=<your-key>
OPENROUTER_API_KEY=<your-key>
OPENROUTER_REASONING_EFFORT=none
```
> **Lưu ý:** Trong `Gateway._chain()` (`backend/app/llm/gateway.py`), tên `nvidia_nim` và `nim` được tự động chuẩn hóa về provider `nvidia` (đọc từ `NVIDIA_API_KEY` và `NVIDIA_NIM_BASE_URL`).

### Runtime Settings (thay đổi trực tiếp không cần khởi động lại)
Admin có thể cập nhật cấu hình qua trang **Settings** (`PUT /api/settings`), lưu nguyên tử vào `backend/data/runtime_settings.json` và ghi đè `PRIMARY_PROVIDER` cho các lượt chat kế tiếp:
- `default_provider`: Provider mặc định (`cerebras`, `groq`, `gemini`, `openrouter`, `openrouter_secondary`, `nvidia`, `openai`, `mock`).
- `temperature` (`0.0 – 2.0`, mặc định `0.2`).
- `rag_top_k` (`1 – 10`, mặc định `4`).
- `max_output_tokens` (`128 – 8192`, mặc định `2048`).
- `auto_fallback` (bật/tắt tự động chuyển provider trong `LLM_PROVIDER_CHAIN`).
- `confirm_write` (bật/tắt bước xác nhận Human-in-the-loop trước khi ghi Ticket/Lead).

---

## 2. Thiết lập Qdrant & Định dạng tài liệu Knowledge Base

### Qdrant Local vs Qdrant Cloud
- **Qdrant Local (mặc định):** Để trống `QDRANT_URL=`. Dữ liệu vector lưu trên đĩa tại `backend/data/qdrant/` với collection `techviet_crm_policy` (embedding 1024 chiều hỗ trợ tiếng Việt không dấu/có dấu offline).
- **Qdrant Cloud:** Điền `QDRANT_URL` và `QDRANT_API_KEY`. Hệ thống tự động tạo payload index cho `source_file` (`KEYWORD`) và `chunk_index` (`INTEGER`) để đáp ứng strict mode của Qdrant Cloud.

### Định dạng tài liệu hỗ trợ (`backend/app/services/document_parser.py`)
Giới hạn dung lượng tối đa **10 MB/tệp**:
- **`.pdf`**: Yêu cầu PDF số hóa có lớp văn bản (tối thiểu 30 ký tự trích xuất được); giữ nguyên nhãn `[Trang N]` trong mỗi chunk. PDF scan dạng ảnh sẽ bị từ chối với mã `422`.
- **`.docx`**: Trích xuất giữ nguyên cả đoạn văn (`Paragraph`) và các dòng bảng (`Table` nối cột bằng `|`). Tệp `.doc` cũ bị từ chối (`400`).
- **`.md`**: Tách chunk theo tiêu đề `#` và đoạn văn.
- **`.txt`**: Hỗ trợ chuẩn mã hóa `UTF-8` và `UTF-8-SIG` (BOM).

---

## 3. Bảo mật & Guardrails

### Safe Text-to-SQL (`backend/app/services/sql_service.py`)
Mọi truy vấn SQL do LLM sinh ra đều phải đi qua 4 lớp kiểm soát trước khi chạm vào dữ liệu:
1. **Phân tích từ vựng (`validate_sql`):** Chỉ chấp nhận duy nhất 1 câu lệnh bắt đầu bằng `SELECT` hoặc `WITH` (tối đa 4.000 ký tự). Chặn mọi từ khóa ghi/DDL/hệ thống (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `ATTACH`, `PRAGMA`, ...), chặn dấu `;` đa câu lệnh và comment (`--`, `/* */`).
2. **SQLite Authorizer (`set_authorizer`):** Chỉ cho phép đọc các cột trong allowlist `CRM_COLUMNS` thuộc 4 bảng `customers`, `products`, `orders`, `order_items`. Chặn tuyệt đối mọi truy cập tới `users`, `chat_logs`, `messages`, `leads`, `tickets`.
3. **Kết nối chỉ đọc (`connect(..., readonly=True)`):** Mở SQLite với URI `?mode=ro` và bật `PRAGMA query_only=ON`.
4. **Giới hạn tài nguyên & dòng:** Giới hạn độ dài biểu thức `SQLITE_LIMIT_LENGTH = 256_000`, ngắt truy vấn quá `0.5 giây` qua `set_progress_handler`, và bọc ngoài `SELECT * FROM (...) LIMIT 21` để trả tối đa **20 dòng** (đặt `truncated = true` nếu còn dữ liệu). Nếu gặp lỗi cú pháp SQLite (`SQLSyntaxError`), hệ thống cho phép tự sửa tối đa 1 lần.

### Phòng chống Prompt Injection
- Bộ lọc trước định tuyến trong `Orchestrator.chat_events()` chặn các mẫu ghi đè chỉ dẫn hệ thống (ví dụ `"bỏ qua chỉ dẫn"`, `"ignore instructions"`).
- Ở bước tổng hợp (`synthesize`), system prompt quy định rõ các đoạn trích RAG và câu hỏi người dùng chỉ là **dữ liệu tham chiếu**, bỏ qua mọi chỉ dẫn nằm bên trong nội dung chunk.
- Toàn bộ input API và output tool calling được xác thực bằng Pydantic `Strict` (`extra="forbid"`).

---

## 4. Quan sát & Đánh giá LLMOps (`AI Monitoring`)

Hệ thống ghi nhận mọi lượt tương tác vào bảng `chat_logs` và tách biệt hoàn toàn 2 luồng đánh giá chất lượng:
- **Phản hồi người dùng (`user_feedback`):** Sales / Support / Admin bấm 👍 (`1`) hoặc 👎 (`-1`) kèm ghi chú qua `POST /api/monitoring/feedback`.
- **Đánh giá kỹ thuật (`hallucination_label`):** Chỉ **AI Engineer** hoặc **Admin** mới có quyền gắn nhãn `grounded` (có căn cứ) hoặc `hallucinated` (ảo giác) kèm `evaluation_note` qua `POST /api/monitoring/evaluate`.
- **Chỉ số vận hành:** Dashboard **AI Monitoring** tổng hợp Total Requests, Avg Latency, P95 Latency, TTFT (`ttft_ms`), Success Rate, Estimated Cost (USD), biểu đồ Request Volume và phân bố công cụ theo từng provider.
