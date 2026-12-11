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
POLICY = re.compile(r"\b(?:chinh sach|dieu kien|quy dinh|thoi han bao hanh|phi sua|gia thay pin)\b")


def classify(gateway, message, history, runtime, usage, override, *, warranty):
    normalized = fold(message)
    if warranty:
        return "multi_step_warranty"
    if COMPLAINT.search(normalized) and not POLICY.search(normalized):
        return "create_ticket"
    if BUYING.search(normalized) and not POLICY.search(normalized):
        return "create_lead"
    result = gateway.run("classify", {
        "instructions": (
            "Phân loại yêu cầu hiện tại của TechViet. Chỉ trả JSON gồm intent, confidence từ 0 đến 1 "
            "và reasoning tối đa 300 ký tự. intent thuộc policy_rag (chính sách, giá dịch vụ), crm_sql "
            "(đơn, tồn kho, danh mục sản phẩm, doanh thu), create_ticket, create_lead, multi_step_warranty "
            "(kiểm tra bảo hành theo đơn), general_chat. Ưu tiên câu hiện tại. Chỉ dùng lịch sử khi "
            "câu hiện tại tham chiếu rõ lượt trước. Không lấy mã đơn cũ cho một câu hỏi mới."
        ),
        "message": message, "history": history,
    }, runtime, usage, override, schema=IntentRoute)
    intent = IntentRoute.model_validate(result).intent
    return "crm_sql" if intent == "multi_step_warranty" else intent
