"""Fictional Vietnamese CRM identities and the supplied retail catalog."""

PRODUCTS = [
    ("iPhone 16 Pro Max 256GB", "Smartphone", 34_990_000, 14, 12),
    ("Sạc nhanh Anker 735 GaNPrime 65W", "Accessory", 1_290_000, 45, 18),
    ('MacBook Air M3 13" 16GB/256GB', "Laptop", 27_490_000, 11, 12),
    ("Samsung Galaxy S25 Ultra 256GB", "Smartphone", 31_990_000, 9, 12),
    ("Chuột không dây Logitech MX Master 3S", "Accessory", 2_490_000, 32, 12),
    ("Dell XPS 15 9530 i7/16GB/512GB", "Laptop", 45_990_000, 6, 24),
    ("Xiaomi 15 Pro 512GB", "Smartphone", 21_490_000, 18, 18),
    ("Tai nghe Sony WH-1000XM5", "Accessory", 7_990_000, 15, 12),
    ("Lenovo ThinkPad X1 Carbon Gen 12", "Laptop", 48_500_000, 5, 36),
    ("iPhone 15 128GB", "Smartphone", 19_490_000, 22, 12),
    ("Bàn phím cơ Keychron K2 Pro", "Accessory", 2_650_000, 27, 12),
    ("ASUS ROG Zephyrus G14 2025", "Laptop", 42_900_000, 4, 24),
    ("Samsung Galaxy Z Flip6 256GB", "Smartphone", 24_990_000, 8, 12),
    ("Ổ cứng di động Samsung T7 Shield 1TB", "Accessory", 2_890_000, 38, 36),
    ("HP Spectre x360 14 Ultra 7", "Laptop", 39_990_000, 7, 12),
    ("OPPO Find X8 Pro 512GB", "Smartphone", 26_990_000, 12, 12),
    ("Màn hình Dell UltraSharp U2723QE 4K", "Accessory", 13_490_000, 10, 36),
    ("MacBook Pro 14 M4 Pro 24GB/512GB", "Laptop", 52_990_000, 6, 12),
    ("Google Pixel 9 Pro 256GB", "Smartphone", 25_500_000, 3, 12),
    ("Hub chuyển đổi Ugreen Revodok Pro 9-in-1", "Accessory", 1_150_000, 52, 18),
]

# Use reserved email domains for fictional contacts.
CUSTOMERS = [
    ("Nguyễn Văn An", "an.nguyen", "anphat", "Công ty TNHH Công nghệ An Phát", "Enterprise"),
    ("Trần Minh Anh", "anh.tran", "minhkhang", "Cổ phần Giải pháp Số Minh Khang", "VIP"),
    ("Lê Hoàng Nam", "nam.le", "sangtaoviet", "Studio Sáng Tạo Việt", "VIP"),
    ("Phạm Thanh Hà", "ha.pham", "hoamai", "Cửa hàng Hoa Mai", "Standard"),
    ("Võ Minh Tuấn", "tuan.vo", "saobac", "Công ty Dịch vụ Sao Bắc", "Enterprise"),
    ("Đặng Quốc Bảo", "bao.dang", "hoangbao", "Hoàng Bảo Media", "Standard"),
    ("Bùi Ngọc Trâm", "tram.bui", "tramstudio", "Trâm Studio", "VIP"),
    ("Hoàng Anh Duy", "duy.hoang", "locphat", "TNHH Tin học Lộc Phát", "Enterprise"),
    ("Vũ Khánh Linh", "linh.vu", "nangsom", "Studio Nắng Sớm", "Standard"),
    ("Đỗ Gia Huy", "huy.do", "datanam", "Công ty Dữ liệu Phương Nam", "Enterprise"),
    ("Ngô Phương Thảo", "thao.ngo", "anhduong", "Thiết kế Ánh Dương", "Standard"),
    ("Hồ Đức Hùng", "hung.ho", "binhminh", "Xưởng In Bình Minh", "VIP"),
    ("Phan Mỹ Duyên", "duyen.phan", "maivang", "Mai Vàng Creative", "Standard"),
    ("Lý Quốc Việt", "viet.ly", "namviet", "TNHH Giải pháp Nam Việt", "Enterprise"),
    ("Đinh Thu Trang", "trang.dinh", "trangphoto", "Trang Photography", "VIP"),
    ("Tạ Nhật Quang", "quang.ta", "kinhbac", "Kinh Bắc Logistics", "Standard"),
    ("Mai Hồng Ngọc", "ngoc.mai", "ngocdesign", "Ngọc Design", "Standard"),
    ("Dương Khôi Nguyên", "nguyen.duong", "mekong", "Công nghệ Mekong", "VIP"),
    ("Trương Thanh Tâm", "tam.truong", "tamsom", "Tâm Sớm Education", "Standard"),
    ("Cao Hải Yến", "yen.cao", "xanhviet", "Xanh Việt Commerce", "Standard"),
]

# Summary, budget in VND, need/budget/timeline evidence, stage, created by AI.
LEADS = [
    ("Trang bị máy trạm cho đội dựng phim", 850_000_000, True, True, True, "Proposal", 1),
    ("Mua laptop cho nhân viên kinh doanh", 240_000_000, True, True, False, "Qualified", 1),
    ("Bổ sung máy dựng ảnh và màn hình", 125_000_000, True, False, True, "Won", 0),
    ("Khảo sát bộ sạc và hub cho cửa hàng", 25_000_000, False, True, False, "New", 0),
    ("Thay mới laptop phòng kỹ thuật", 520_000_000, True, True, False, "Proposal", 1),
    ("Đặt điện thoại quay nội dung theo đợt", 75_000_000, True, False, True, "Qualified", 0),
    ("Thăm dò gói phụ kiện cho studio", 32_000_000, False, False, True, "Lost", 0),
    ("Mua thiết bị cho chi nhánh mới", 410_000_000, True, True, True, "Won", 1),
    ("Khảo sát màn hình và tai nghe", 39_000_000, True, False, False, "New", 1),
    ("Báo giá bộ laptop lưu động", 95_000_000, True, True, False, "Lost", 0),
]

# Subject, description, category, sentiment, priority, status, department, created by AI.
TICKETS = [
    ("MacBook Air M3 bị sọc màn hình sau 5 ngày sử dụng", "Màn hình có sọc dọc khi khởi động, khách đã gửi ảnh và đề nghị kiểm tra.", "support", "negative", "urgent", "open", "support", 1),
    ("Giao hàng đơn DH018 chậm 3 ngày so với hẹn", "Khách cần lịch giao cập nhật để bố trí người nhận tại văn phòng.", "delivery", "negative", "high", "open", "logistics", 1),
    ("Yêu cầu xuất hóa đơn VAT cho đơn hàng doanh nghiệp", "Kế toán đã gửi thông tin pháp nhân để đối chiếu trước khi xuất hóa đơn.", "billing", "neutral", "medium", "in_progress", "finance", 0),
    ("Galaxy S25 Ultra không nhận sạc nhanh", "Máy chỉ báo sạc thường dù dùng bộ sạc tương thích, cần kiểm tra cổng USB-C.", "support", "negative", "high", "in_progress", "support", 1),
    ("Đổi địa chỉ nhận iPhone 15", "Khách yêu cầu giao đến địa chỉ văn phòng trong giờ làm việc.", "delivery", "neutral", "medium", "open", "logistics", 0),
    ("Dell XPS 15 tự tắt khi render", "Máy tắt hai lần lúc xuất video, khách cần hỗ trợ để tiếp tục làm việc.", "support", "negative", "urgent", "open", "support", 1),
    ("Hỏi hạn bảo hành ổ Samsung T7", "Đã gửi thời hạn bảo hành và hướng dẫn giữ hóa đơn điện tử.", "support", "positive", "low", "resolved", "support", 0),
    ("Chuột Logitech cuộn không đều", "Đã kiểm tra cài đặt và xác nhận chuột hoạt động ổn định sau cập nhật.", "support", "positive", "low", "resolved", "support", 0),
    ("Đề nghị hoàn tiền phụ kiện giao nhầm", "Khách đã trả phụ kiện và đang chờ đối chiếu giao dịch.", "returns", "negative", "high", "in_progress", "finance", 1),
    ("Cần tư vấn kết nối màn hình Dell qua USB-C", "Khách hỏi về cáp hiển thị và công suất cấp nguồn cho laptop.", "support", "neutral", "low", "open", "support", 0),
    ("Kiểm tra màu và layout bàn phím Keychron", "Đã xác nhận đúng phiên bản và gửi ảnh bàn phím cho khách.", "general", "positive", "low", "resolved", "support", 0),
    ("Tai nghe Sony mất kết nối Bluetooth", "Khách muốn kiểm tra hiện tượng ngắt kết nối khi chuyển giữa hai thiết bị.", "support", "negative", "medium", "in_progress", "support", 1),
    ("Gộp phụ kiện vào đơn giao buổi chiều", "Bộ phận kho đã đóng chung phụ kiện và xác nhận với khách.", "delivery", "positive", "low", "resolved", "logistics", 0),
    ("Cần bản sao hóa đơn mua MacBook Pro", "Khách chưa tìm thấy email hóa đơn và đã cung cấp mã đơn.", "billing", "neutral", "medium", "open", "finance", 0),
    ("Đổi hub Ugreen nhận thiếu cáp", "Cửa hàng đã bàn giao hub đủ phụ kiện và khách xác nhận nhận hàng.", "returns", "positive", "medium", "resolved", "support", 1),
]
