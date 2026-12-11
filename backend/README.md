# Backend AI CRM Copilot

Backend FastAPI dùng SQLite và Qdrant. Chế độ mặc định dùng Mock và Qdrant local. Yêu cầu Python 3.11 trở lên.

1. Từ thư mục `backend/`, chạy `python -m pip install -r requirements.txt`.
2. Chạy `python scripts/seed_db.py` rồi `python scripts/ingest_knowledge.py`.
3. Chạy `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Mở [Swagger UI](http://127.0.0.1:8000/docs).

```mermaid
flowchart LR
    UI --> API[FastAPI và RBAC]
    API --> S[Services]
    S --> G[OpenAI-compatible gateway và Mock]
    S --> V[Qdrant]
    S --> DB[SQLite]
```

`POST /api/auth/demo-login` nhận `{"role":"admin"}`. Các role khác gồm `sales`, `support` và `ai_engineer`. Dùng access token trả về trong header `Authorization: Bearer …`. Tắt đăng nhập 1-click bằng `DEMO_LOGIN=false` khi chia sẻ máy chủ. Thiết lập JWT secret qua biến môi trường để giữ hiệu lực token giữa các lần khởi động.

Sao chép `.env.example` thành `.env` trong backend và điền thông tin kết nối. Chọn provider bằng `PRIMARY_PROVIDER` hoặc `PUT /api/settings`. Mặc định chuỗi dự phòng là OpenRouter chính, OpenRouter phụ, Cerebras, Groq, NVIDIA rồi Mock. Tên model lấy theo cấu hình. Giá chỉ được cộng cho các model có đơn giá tham chiếu trong bảng giá. Model live có thể khác nhau về hỗ trợ gọi công cụ và structured output.

Qdrant local ghi vào `data/qdrant`. Để kết nối máy chủ Qdrant, điền `QDRANT_URL` và `QDRANT_API_KEY`, rồi chọn collection CRM phù hợp với vector cosine 1.024 chiều trước khi ingest. Dữ liệu chính sách dùng đặc trưng văn bản tiếng Việt cục bộ và cấu hình riêng với các collection ngoài dự án.

Chạy `pytest -v` và `python scripts/run_eval.py` từ thư mục backend. Bộ đánh giá tạo cơ sở dữ liệu tạm và ghi `docs/eval_report.md`.

Đặc tả gốc được lưu trong `docs/SPEC.md`. Backend sử dụng Qdrant theo yêu cầu cập nhật.
