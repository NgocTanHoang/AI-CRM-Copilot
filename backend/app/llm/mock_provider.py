"""Deterministic offline adapter for all four tools."""
import re
from time import sleep
from app.services.crm_service import extract_lead_contact
from app.services.rag_service import fold


class MockProvider:
    def stream(self, data, delay: float):
        for chunk in re.findall(r"(?:\S+\s*){1,3}|\s+", data["fallback_answer"]):
            if delay:
                sleep(delay)
            yield chunk

    def run(self, stage, data, tools):
        if stage == "synthesize":
            return data["fallback_answer"]
        if stage == "customer_summary":
            facts = data["facts"]
            spend = f"{facts['spend']:,}".replace(",", ".")
            parts = [f"Khách hạng {facts['tier']} có {facts['orders']} đơn hàng, "
                     f"trong đó {facts['completed']} đơn đã hoàn tất với tổng chi tiêu {spend} ₫."]
            if "open_tickets" in facts:
                parts.append(f"Còn {facts['open_tickets']} ticket chưa giải quyết.")
            if "active_leads" in facts:
                parts.append(f"Có {facts['active_leads']} lead đang theo dõi.")
            return " ".join(parts)
        message = data["message"]
        normalized = fold(message)
        order = re.search(r"\bDH-?\d{3,5}\b", message, re.I | re.ASCII)
        steps = data.get("steps", [])
        warranty = order and "bao hanh" in normalized
        if stage == "classify":
            decision = self.run("route", data, dict.fromkeys(
                ("search_policy", "query_crm_db", "create_crm_ticket", "create_lead")
            ))
            intents = {"search_policy":"policy_rag", "query_crm_db":"crm_sql",
                       "create_crm_ticket":"create_ticket", "create_lead":"create_lead"}
            return {"intent":"multi_step_warranty" if warranty else intents.get(decision[0], "general_chat")
                    if decision else "general_chat", "confidence":1.0,"reasoning":"Mock"}
        if stage == "draft_lead":
            decision = self.run("route", data, {"create_lead": None})
            return decision[1] if decision else None
        if stage == "sql":
            if order:
                number = int(re.sub(r"\D", "", order[0]))
                return {"sql": "SELECT o.order_code,o.customer_id,o.created_at,o.status,p.name,p.category,p.warranty_months "
                        "FROM orders o JOIN order_items i ON o.id=i.order_id JOIN products p ON i.product_id=p.id "
                        f"WHERE o.order_code IN ('DH{number:03}','DH-{number:05}')"}
            if "doanh thu" in normalized:
                return {"sql":"SELECT SUM(total_amount) AS revenue FROM orders WHERE status='completed'"}
            if "don hang" in normalized:
                return {"sql":"SELECT order_code,status,total_amount,created_at FROM orders ORDER BY created_at DESC"}
            sku = re.search(r"\bTV-\d{3}\b", message, re.I | re.ASCII)
            product_kw = next((kw for kw in (
                "màn hình", "iphone", "macbook", "dell", "asus", "lenovo", "hp",
                "samsung", "xiaomi", "oppo", "pixel", "sony", "anker", "logitech", "keychron", "ugreen",
            ) if fold(kw) in normalized), None)
            if sku:
                clause = f" WHERE sku='{sku[0].upper()}'"
            elif product_kw:
                clause = f" WHERE LOWER(name) LIKE '%{product_kw}%' AND LOWER(status) = 'active'"
            elif "laptop" in normalized:
                clause = " WHERE LOWER(category) = LOWER('Laptop')"
            else:
                clause = ""
            order_by = ""
            if "ton kho" in normalized:
                if "it den nhieu" in normalized or "tang dan" in normalized:
                    order_by = " ORDER BY stock_qty ASC"
                elif "nhieu den it" in normalized or "giam dan" in normalized:
                    order_by = " ORDER BY stock_qty DESC"
            return {"sql":"SELECT sku,name,stock_qty,price_vnd FROM products" + clause + order_by}
        if stage != "route":
            return ""
        inventory_lead = (
            not warranty
            and any(x in normalized for x in ("con khong", "con hang", "ton kho", "kiem tra"))
            and any(x in normalized for x in ("len don", "dat don", "tao lead", "tao don", "mua", "dat hang"))
        )
        if inventory_lead and not steps and "query_crm_db" in tools:
            return "query_crm_db", {"natural_language_question": message}
        if inventory_lead and len(steps) == 1 and "create_lead" in tools:
            out = steps[0].get("output") or {}
            cols, rows = out.get("columns") or [], out.get("rows") or []
            for row in rows:
                item = dict(zip(cols, row))
                if int(item.get("stock_qty") or 0) > 0:
                    cname, cinfo = extract_lead_contact(message)
                    if cinfo:
                        return "create_lead", {
                            "contact_name": cname or "Khách hàng",
                            "contact_info": cinfo,
                            "company": "",
                            "need_summary": f"Đặt mua {item.get('name', 'sản phẩm')} (Còn {item.get('stock_qty', 0)} trong kho)",
                            "estimated_value": int(item.get("price_vnd") or 0),
                            "has_clear_need": True,
                            "has_defined_budget": bool(item.get("price_vnd")),
                            "has_specific_timeline": False,
                        }
            return None
        if warranty and not steps and "query_crm_db" in tools:
            return "query_crm_db", {"natural_language_question": message}
        if warranty and len(steps) == 1 and "search_policy" in tools:
            product_name = ""
            out = steps[0].get("output") or {}
            cols, rows = out.get("columns") or [], out.get("rows") or []
            if rows:
                for key in ("product_name", "name"):
                    if key in cols:
                        product_name = str(rows[0][cols.index(key)] or "").strip()
                        break
            query = f"chính sách bảo hành điều kiện bảo hành lỗi màn hình {product_name}".strip()
            return "search_policy", {"query": query}
        if ("create_crm_ticket" in tools and ((warranty and len(steps)==2 and data.get("warranty_eligible")) or
                (not steps and not warranty and any(x in normalized for x in ("tao ticket","tao phieu","khieu nai","tao yeu cau"))))):
            return "create_crm_ticket", {
                "customer_name":"Khách hàng", "customer_id":data.get("warranty_customer"), "subject":message[:160],
                "description":message, "category":"warranty_repair" if warranty or "sua" in normalized else "general",
                "sentiment":"negative" if "khieu nai" in normalized else "neutral", "priority":"medium",
                "assigned_department":"support"}
        if steps:
            return None
        if "create_lead" in tools and any(x in normalized for x in ("lead","tu van mua","so luong lon","can mua","muon mua")):
            cname, cinfo = extract_lead_contact(message)
            amount = re.search(r"(\d+)\s*trieu", normalized)
            if cinfo and cname:
                return "create_lead", {"contact_name":cname,"contact_info":cinfo,"company":"",
                    "need_summary":message,"estimated_value":int(amount[1])*1_000_000 if amount else 0,
                    "has_clear_need":"mua" in normalized,"has_defined_budget":bool(amount),
                    "has_specific_timeline":bool(re.search(r"\b(?:thang|tuan|ngay)\s+\d+", normalized))}
        if "search_policy" in tools and any(x in normalized for x in (
                "bao hanh","doi tra","khau hao","hoan tien","giao hang","tra gop","uu dai","vip","chinh sach",
                "chiet khau","cong no","bao nhieu phan tram","dieu kien","quy dinh","tro gia","thu cu","muon may","xuat hoa don","vat"
        )):
            return "search_policy", {"query":message}
        if "query_crm_db" in tools and (order or any(x in normalized for x in ("ton kho","don hang","doanh thu","sku","san pham","laptop"))):
            return "query_crm_db", {"natural_language_question":message}
        return None
