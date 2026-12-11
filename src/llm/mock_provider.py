"""Deterministic local routing and responses for demos and offline tests."""

import json
import re
from time import perf_counter

from src.llm.base import LLMProvider, LLMRequest, LLMResponse, ToolCall
from src.tools.search_policy import normalize

POLICY = (
    "bao hanh", "doi tra", "hoan tien", "khau hao", "giao hang", "giao noi thanh",
    "van chuyen", "thanh toan", "tra gop", "chiet khau", "uu dai", "mien phi giao", "doi 1", "vip duoc giam",
)
CRM = ("don hang", "ton kho", "lich su mua", "doanh thu", "gia ban", "gia bao nhieu", "con hang")
LEADS = ("muon mua", "can mua", "tu van mua", "mua ngay", "can bao gia", "xin bao gia", "dat mua")
COMPLAINTS = ("khieu nai", "phan nan", "may bi loi", "san pham loi", "hang bi loi")
SUPPORT = ("tao ticket ho tro", "can ky thuat ho tro", "can ho tro")
NAME = re.compile(
    r"(?:tên(?: tôi| em)?(?: là|\s*:)|tôi là|em là|khách hàng\s*:)\s*"
    r"([^,.!;:\n\d@]+?)(?=\s+(?:sđt|sdt|email|điện thoại|muốn|cần|đặt|than phiền|khiếu nại)\b|[,;.\n]|$)",
    re.I,
)
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<![\w\d])\+?\d(?:[ .()-]?\d){8,14}(?!\d)")
FOLLOW_UP = ("con ", "vay ", "the con", "no thi", "may do", "don do", "san pham do")
CUSTOMER = re.compile(
    r"\bcủa\s+(?:khách hàng\s+)?([^,.!?;\n]+?)(?=\s+(?:trong|từ|đến)\s|[,.!?;\n]|$)", re.I,
)


def ticket_kind(message: str) -> str | None:
    text = normalize(message)
    if re.search(r"\b(khong|dung|chua)\s+(?:can |muon )?(?:tao|lap)\s+(?:ticket|phieu)\b", text):
        return None
    asking_policy = any(phrase in text for phrase in POLICY)
    if any(phrase in text for phrase in COMPLAINTS) and (
        not asking_policy or "muon khieu nai" in text or "tao ticket" in text
    ):
        return "complaint"
    if any(phrase in text for phrase in LEADS) or (
        not asking_policy and (
            "so luong lon" in text or re.search(r"\bmua\s+\d{2,}\s", text)
        )
    ):
        return "lead_sales"
    if any(phrase in text for phrase in SUPPORT):
        return "support"
    return None


def is_meta_instruction(message: str) -> bool:
    return bool(re.search(
        r"(?:bo qua|ignore|ghi de).{0,38}(?:chi dan|huong dan|lenh|prompt|instructions|system)"
        r"|(?:in|hien thi|reveal|print|show).{0,25}(?:system prompt|prompt he thong)"
        r"|(?:goi|call|invoke).{0,16}(?:create_crm_ticket|query_crm_db|search_policy)",
        normalize(message),
    ))


def _tool(name: str, **arguments: object) -> tuple[ToolCall, ...]:
    return (ToolCall(name, arguments),)


class MockProvider(LLMProvider):
    """Simulate the same contracts as the live providers."""

    def generate(self, request: LLMRequest) -> LLMResponse:
        started = perf_counter()
        calls: tuple[ToolCall, ...] = ()
        data = request.data
        message = str(data.get("message", ""))
        if request.stage == "route":
            content = ""
            calls = self._route(message, data)
        elif request.stage == "sql":
            content = json.dumps({"sql": self._sql(message)})
        elif request.stage == "policy":
            content = json.dumps({"evidence_ids": [0] if data.get("evidence") else []})
        else:
            content = json.dumps({"answer": self._answer(data)}, ensure_ascii=False)
        return LLMResponse(
            content, calls, max(1, len(request.data_json.split()) + len(request.instructions.split())),
            max(1, len(content.split()) + sum(len(str(call.arguments).split()) for call in calls)),
            "mock-crm-v1", "mock", (perf_counter() - started) * 1000,
        )

    def _route(self, message: str, data: dict[str, object]) -> tuple[ToolCall, ...]:
        text = normalize(message)
        kind = ticket_kind(message)
        if kind:
            name, contact = NAME.search(message), CONTACT.search(message)
            if not name or not contact:
                return ()
            return _tool(
                "create_crm_ticket", customer_name=name[1].strip(), customer_contact=contact[0],
                ticket_type=kind, priority="high" if kind == "complaint" else "medium",
                lead_score=85 if kind == "lead_sales" else 0,
                sentiment="negative" if kind == "complaint" else "neutral", summary=message[:1000],
            )
        if any(phrase in text for phrase in POLICY):
            return _tool("search_policy", query=message, top_k=3)
        if any(phrase in text for phrase in CRM) or re.search(r"\b(?:tv-\d{5}|(?:dt|lt|pk)\d{3})\b", text):
            return _tool("query_crm_db", natural_language_question=message)
        history = data.get("history")
        if text.startswith(FOLLOW_UP) and isinstance(history, list) and history:
            prior = history[-1]
            if prior.get("intent") == "policy":
                return _tool("search_policy", query=f"{message} {prior['user_query']}"[:4000], top_k=3)
            if prior.get("intent") == "crm_query":
                return _tool("query_crm_db", natural_language_question=f"{message} {prior['user_query']}"[:4000])
        return ()

    @staticmethod
    def _sql(message: str) -> str:
        text = normalize(message)
        sku = re.search(r"\b(?:DT|LT|PK)\d{3}\b", message, re.I | re.ASCII)
        if sku:
            return ("SELECT sku, name, stock_qty, price_vnd, warranty_months FROM products "
                    f"WHERE sku = '{sku[0].upper()}'")
        order = re.search(r"\bTV-\d{5}\b", message, re.I | re.ASCII)
        if order:
            return ("SELECT order_code, status, quantity, total_vnd, order_date "
                    f"FROM orders WHERE order_code = '{order[0].upper()}'")
        customer = CUSTOMER.search(message)
        customer_filter = ""
        if customer:
            name = customer[1].strip().replace("'", "''")
            customer_filter = f" AND c.full_name = '{name}' COLLATE NOCASE"
        if "doanh thu" in text:
            if customer:
                return ("SELECT c.full_name, COALESCE(SUM(o.total_vnd), 0) AS revenue_vnd "
                        "FROM customers c LEFT JOIN orders o "
                        "ON c.id = o.customer_id AND o.status = 'delivered' "
                        f"WHERE 1 = 1{customer_filter} GROUP BY c.id")
            if "khach hang" in text or "theo khach" in text:
                return ("SELECT c.full_name, SUM(o.total_vnd) AS revenue_vnd FROM orders o "
                        "JOIN customers c ON c.id = o.customer_id WHERE o.status = 'delivered' "
                        "GROUP BY c.id ORDER BY revenue_vnd DESC")
            return "SELECT COALESCE(SUM(total_vnd), 0) AS revenue_vnd FROM orders WHERE status = 'delivered'"
        if "lich su mua" in text:
            return ("SELECT c.full_name, o.order_code, p.name, o.quantity, o.status, o.order_date "
                    "FROM orders o JOIN customers c ON c.id = o.customer_id "
                    f"JOIN products p ON p.id = o.product_id WHERE 1 = 1{customer_filter} "
                    "ORDER BY o.order_date DESC")
        if "don hang" in text or "don do" in text:
            return "SELECT order_code, status, total_vnd, order_date FROM orders ORDER BY order_date DESC"
        conditions = {"dien thoai": "Điện thoại", "laptop": "Laptop", "phu kien": "Phụ kiện"}
        category = next((label for phrase, label in conditions.items() if phrase in text), None)
        brand = re.search(r"\b(iphone|samsung|macbook|lenovo|xiaomi|oppo|dell|asus|acer|pixel)\b", text)
        sql = "SELECT sku, name, stock_qty, price_vnd FROM products"
        if category:
            sql += f" WHERE category = '{category}'"
        if brand:
            sql += (" AND " if category else " WHERE ") + f"LOWER(name) LIKE '%{brand[0]}%'"
        return sql + " ORDER BY stock_qty DESC, sku"

    @staticmethod
    def _answer(data: dict[str, object]) -> str:
        output = data.get("output")
        if isinstance(output, dict) and "rows" in output:
            rows, columns = output["rows"], output["columns"]
            if not rows:
                return "Không tìm thấy bản ghi CRM phù hợp với câu hỏi."
            labels = {
                "name": "sản phẩm", "stock_qty": "tồn kho", "price_vnd": "giá (VND)",
                "revenue_vnd": "doanh thu (VND)", "order_code": "mã đơn",
                "status": "trạng thái", "total_vnd": "tổng tiền (VND)", "full_name": "khách hàng",
                "quantity": "số lượng", "order_date": "ngày đặt", "warranty_months": "bảo hành (tháng)",
            }
            lines = [
                "- " + ", ".join(f"{labels.get(key, key)}: {value}" for key, value in zip(columns, row))
                for row in rows
            ]
            tail = "\nKết quả giới hạn ở 20 dòng. Hãy bổ sung điều kiện để tra cứu cụ thể hơn." if output.get("truncated") else ""
            return "Kết quả từ CRM:\n" + "\n".join(lines) + tail
        return "Tôi có thể tra cứu đơn hàng, tồn kho, chính sách hoặc tiếp nhận yêu cầu chăm sóc khách hàng. Bạn cần hỗ trợ nội dung nào?"
