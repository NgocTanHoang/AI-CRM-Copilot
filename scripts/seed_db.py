"""Seed fictional Vietnamese customers, device inventory and orders."""

import sys
from datetime import date, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import Settings
from src.db.sqlite_client import connect, initialize

NAMES = (
    "Nguyễn Minh Anh", "Trần Quốc Bảo", "Lê Thanh Bình", "Phạm Thu Hà",
    "Võ Nhật Huy", "Hoàng Gia Linh", "Đặng Mỹ Loan", "Bùi Thảo My",
    "Đỗ Hoàng Nam", "Ngô Minh Ngọc", "Hồ Quang Phúc", "Đinh Văn Sơn",
    "Vũ Tuệ Tâm", "Phan Đức Thắng", "Mai Khánh Vy",
)
PRODUCTS = [
    ("DT001", "iPhone 16 128GB", "Điện thoại", 19990000, 28, 12),
    ("DT002", "iPhone 16 Pro 256GB", "Điện thoại", 28490000, 9, 12),
    ("DT003", "Samsung Galaxy S25", "Điện thoại", 18990000, 14, 12),
    ("DT004", "Samsung Galaxy A56", "Điện thoại", 9490000, 32, 12),
    ("DT005", "Xiaomi Redmi Note 14", "Điện thoại", 4990000, 40, 18),
    ("DT006", "OPPO Reno13", "Điện thoại", 11490000, 0, 12),
    ("DT007", "Google Pixel 9", "Điện thoại", 16990000, 6, 12),
    ("LT001", "MacBook Air M4 13 inch", "Laptop", 24990000, 15, 12),
    ("LT002", "MacBook Pro M4 14 inch", "Laptop", 39990000, 6, 12),
    ("LT003", "Dell Inspiron 14 5440", "Laptop", 16990000, 13, 12),
    ("LT004", "Lenovo ThinkPad E14", "Laptop", 21990000, 7, 24),
    ("LT005", "ASUS Vivobook 15 OLED", "Laptop", 17490000, 12, 24),
    ("LT006", "Acer Aspire 5", "Laptop", 13990000, 11, 12),
    ("LT007", "HP Pavilion Aero 13", "Laptop", 18990000, 4, 12),
    ("PK001", "Tai nghe AirPods 4", "Phụ kiện", 3490000, 45, 12),
    ("PK002", "Củ sạc Anker Nano 30W", "Phụ kiện", 490000, 70, 18),
    ("PK003", "Cáp USB-C Ugreen 100W", "Phụ kiện", 290000, 100, 12),
    ("PK004", "Chuột Logitech MX Master 3S", "Phụ kiện", 2390000, 24, 12),
    ("PK005", "Bàn phím Keychron K2", "Phụ kiện", 1890000, 17, 12),
    ("PK006", "Pin dự phòng Xiaomi 10.000 mAh", "Phụ kiện", 590000, 37, 12),
]


def seed(path: Path) -> None:
    """Insert fixed sample rows without overwriting existing records."""
    initialize(path)
    base_date = date(2026, 11, 1)
    with connect(path) as db:
        db.executemany(
            """INSERT INTO customers(id, full_name, phone, email, tier, created_at)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            [(i, name, f"000000{i:04d}", f"khach{i:02d}@example.test",
              ("VIP", "Standard", "Enterprise")[i % 3],
              (base_date - timedelta(days=i * 5)).isoformat())
             for i, name in enumerate(NAMES, 1)],
        )
        db.executemany(
            """INSERT INTO products(id, sku, name, category, price_vnd, stock_qty, warranty_months)
               VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            [(i, *item) for i, item in enumerate(PRODUCTS, 1)],
        )
        orders = []
        for i in range(1, 41):
            product_id = (i * 7 - 1) % 20 + 1
            quantity = 2 if i % 7 == 0 else 1
            status = ("delivered", "shipping", "delivered", "pending", "cancelled")[i % 5]
            orders.append((i, f"TV-{i:05d}", (i - 1) % 15 + 1, product_id, quantity,
                           quantity * PRODUCTS[product_id - 1][3], status,
                           (base_date + timedelta(days=i - 1)).isoformat()))
        db.executemany(
            """INSERT INTO orders(id, order_code, customer_id, product_id, quantity,
                                  total_vnd, status, order_date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            orders,
        )


if __name__ == "__main__":
    settings = Settings()
    seed(settings.db_path)
    print(f"Seed OK: {settings.db_path} (15 customers, 20 products, 40 orders)")
