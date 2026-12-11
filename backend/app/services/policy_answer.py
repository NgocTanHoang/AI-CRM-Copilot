"""Select grounded excerpts for the questions asked in a policy lookup."""
import re

from app.services.rag_service import fold

FOLLOW_UP = re.compile(
    r",?\s+(?:và|đồng thời)\s+(?=(?:có |điều kiện|nếu |cần |phí |thời hạn))",
    re.I,
)
DOCUMENT_METADATA = re.compile(r"\*\*(?:Mã tài liệu|Hiệu lực từ|Phạm vi áp dụng):\*\*", re.I)


def policy_excerpts(index, question: str, query: str, top_k: int) -> list[dict]:
    parts = FOLLOW_UP.split(question, maxsplit=1)
    queries = parts if len(parts) > 1 and top_k > 1 else [query]
    lookup_queries = [
        f"Điều kiện tiếp nhận thiết bị cũ khi thu cũ đổi mới. {part}"
        if "thu cu" in fold(question) and re.search(r"\b(?:dieu kien|tinh trang)\b", fold(part))
        else part
        for part in queries
    ]
    candidates = index.search_parts(lookup_queries, max(top_k, 8))
    selected = {}
    explicit_tier = re.search(r"\b(?:vip|standard|enterprise)\b", fold(question))
    for number, (part, hits) in enumerate(zip(queries, candidates)):
        normalized = fold(part)
        conditions = "dieu kien" in normalized or "tinh trang" in normalized
        bonus = "tro gia" in normalized and explicit_tier is not None
        ranked = []
        for hit in hits:
            content = hit["content"]
            if DOCUMENT_METADATA.search(content):
                continue
            text = fold(content)
            heading = fold(content.splitlines()[0])
            weight = hit["similarity_score"]
            if conditions and ("dieu kien" in heading or "tinh trang" in heading):
                weight += 0.5
                if "thiet bi cu" in heading or "tiep nhan" in heading:
                    weight += 0.3
            if bonus and explicit_tier:
                if "tro gia" in text and re.search(rf"\b{explicit_tier[0]}\b", text):
                    weight += 0.6
                elif "tro gia" in heading:
                    continue
            ranked.append((weight, hit))
        limit = top_k if len(queries) == 1 else (1 if number == 0 else top_k - 1)
        for _, hit in sorted(ranked, key=lambda entry: entry[0], reverse=True)[:limit]:
            selected[(hit["source_file"], hit["chunk_index"])] = hit
    return list(selected.values())


def render_excerpts(excerpts: list[dict], max_chars: int = 420) -> str:
    """Build a concise plain-text summary from policy excerpts for fallback replies."""
    lines: list[str] = []
    for hit in excerpts:
        for raw in hit["content"].splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or re.fullmatch(r"\|[\s:-|]+\|", line):
                continue
            cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", line).lstrip("-* ").strip()
            if cleaned.startswith("|") and cleaned.endswith("|"):
                cleaned = " — ".join(cell.strip() for cell in cleaned.strip("|").split("|") if cell.strip())
            if cleaned and cleaned not in lines:
                lines.append(cleaned)
            if sum(len(item) for item in lines) >= max_chars:
                break
        if sum(len(item) for item in lines) >= max_chars:
            break
    summary = "\n".join(lines[:4])
    return summary[:max_chars].rstrip() + ("…" if len(summary) > max_chars else "")
