"""Current-message routing rules and the structured classification contract."""
import re

from app.schemas import IntentRoute
from app.services.rag_service import fold

ROUTE_TO_TOOL = {"policy_rag":"search_policy", "crm_sql":"query_crm_db",
                 "create_ticket":"create_crm_ticket", "create_lead":"create_lead"}
COMPLAINT = re.compile(r"\b(?:bi soc|hong|khieu nai|buc xuc|chua co ky thuat|bi loi|khong len nguon)\b")
BUYING = re.compile(
    r"\b(?:bao gia|ngan sach|mua\s+\d+\s+(?:chiec|cai|may|laptop)|mua so luong lon)\b"
    r"|\bcong ty\b.{0,40}\b(?:can mua|muon mua|mua|dat hang)\b"
    r"|\b(?:can mua|muon mua|mua)\b.{0,30}\bcong ty\b"
)
POLICY = re.compile(
    r"\b(?:chinh sach|dieu kien|quy dinh|thoi han bao hanh|phi sua|gia thay pin|"
    r"chiet khau|cong no|bao nhieu phan tram|tro gia|thu cu|muon may|xuat hoa don|vat)\b"
)
EXPLICIT_SQL = re.compile(r"\b(?:dh-?\d{3,5}|sku|tv-\d{3}|ton kho|doanh thu|liet ke|danh sach|top khach hang)\b")
INVENTORY_CHECK = re.compile(r"\b(?:con khong|con hang|ton kho|kiem tra san pham|kiem tra)\b")
ORDER_OR_LEAD = re.compile(r"\b(?:len don|dat don|tao lead|tao don|mua|dat hang)\b")


def classify(gateway, message, history, runtime, usage, override, *, warranty):
    normalized = fold(message)
    if warranty:
        return "multi_step_warranty"
    if INVENTORY_CHECK.search(normalized) and ORDER_OR_LEAD.search(normalized) and not POLICY.search(normalized):
        return "multi_step_inventory_lead"
    if COMPLAINT.search(normalized) and not POLICY.search(normalized):
        return "create_ticket"
    if BUYING.search(normalized) and not POLICY.search(normalized):
        return "create_lead"
    if POLICY.search(normalized) and not EXPLICIT_SQL.search(normalized):
        return "policy_rag"
    result = gateway.run("classify", {
        "instructions": (
            "Phân loại yêu cầu hiện tại của TechViet. Chỉ trả JSON gồm intent, confidence từ 0 đến 1 "
            "và reasoning tối đa 300 ký tự. intent thuộc policy_rag (chính sách, chiết khấu, công nợ, "
            "điều kiện, giá dịch vụ), crm_sql (tra mã đơn DH..., tồn kho, danh sách sản phẩm, doanh thu, "
            "top khách hàng), create_ticket, create_lead, multi_step_warranty (kiểm tra bảo hành theo đơn), "
            "general_chat. Ưu tiên câu hiện tại. Nếu hỏi quy định/chính sách/chiết khấu/công nợ dù có nhắc "
            "'đơn hàng' hay 'laptop', chọn policy_rag. Chỉ dùng lịch sử khi câu hiện tại tham chiếu rõ lượt trước."
        ),
        "message": message, "history": history,
    }, runtime, usage, override, schema=IntentRoute)
    intent = IntentRoute.model_validate(result).intent
    return "crm_sql" if intent == "multi_step_warranty" else intent
