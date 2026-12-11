"""Evaluate the CRM Copilot in Mock mode and write a Markdown report."""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from app.config import Config
from app.db.sqlite import connect
from app.main import create_app
from scripts.seed_db import seed


def check_case(client: TestClient, headers: dict, case: dict) -> tuple[list[str], list[str]]:
    response = client.post(
        "/api/copilot/chat", headers=headers,
        json={"message": case["message"], "provider_override": "mock"},
    )
    if not response.is_success:
        return [], [f"HTTP {response.status_code}"]
    result = response.json()
    trace = result.get("tool_trace") or {}
    tools = [step["tool"] for step in trace.get("steps", [])]
    errors = []
    if trace.get("provider") != "mock":
        errors.append("Nhà cung cấp khác Mock.")
    if tools != case["tools"]:
        errors.append("Sai thứ tự công cụ.")
    if "citations" in case and bool(result.get("citations")) != case["citations"]:
        errors.append("Sai trạng thái trích dẫn.")
    if "rows" in case and (result.get("sql_table") or {}).get("row_count") != case["rows"]:
        errors.append("Sai số dòng SQL.")
    pending = result.get("pending_action")
    if "pending" in case and bool(pending) != case["pending"]:
        errors.append("Sai trạng thái chờ xác nhận.")
    if pending and (not pending.get("action_id") or not tools or pending.get("tool") != tools[-1]):
        errors.append("Hành động chờ xác nhận thiếu mã hoặc sai công cụ.")
    log = client.get(f"/api/monitoring/logs/{result.get('log_id')}", headers=headers)
    if not log.is_success:
        errors.append(f"Không đọc được log. HTTP {log.status_code}.")
    else:
        entry = log.json()
        if (entry.get("trace_id") != result.get("trace_id") or entry.get("status") != "success"
                or [step["tool"] for step in entry.get("steps", [])] != tools):
            errors.append("Trace không khớp nhật ký.")
    return tools, errors


def markdown_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def ai_records(path: Path) -> set[tuple[str, int]]:
    with connect(path, readonly=True) as db:
        return {
            (table, row["id"])
            for table in ("tickets", "leads")
            for row in db.execute(f"SELECT id FROM {table} WHERE created_by_ai=1")
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data/eval_dataset.json")
    parser.add_argument("--report", type=Path, default=ROOT.parent / "docs/eval_report.md")
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8-sig"))
    if not isinstance(dataset, list) or not dataset:
        parser.error("Dataset must be a nonempty JSON array.")

    results = []
    with TemporaryDirectory(prefix="techviet-eval-") as folder:
        path = Path(folder)
        config = Config(
            _env_file=None, db_path=path / "crm.db", qdrant_path=path / "qdrant",
            knowledge_path=ROOT / "data/knowledge", qdrant_url="", qdrant_collection="crm_eval",
            primary_provider="mock", demo_login=True,
        )
        seed(config.db_path)
        seeded_ai_records = ai_records(config.db_path)
        with TestClient(create_app(config)) as client:
            for file in sorted(config.knowledge_path.glob("*.md")):
                client.app.state.index.index(file.name, file.read_bytes())
            reply = client.post("/api/auth/demo-login", json={"role": "admin"})
            reply.raise_for_status()
            headers = {"Authorization": "Bearer " + reply.json()["access_token"]}
            for case in dataset:
                tools, errors = check_case(client, headers, case)
                results.append((case["message"], case["tools"], tools, errors))
        ai_writes = len(ai_records(config.db_path) - seeded_ai_records)

    passed = sum(not errors for _, _, _, errors in results)
    body = [
        "# Đánh giá Copilot ở chế độ Mock", "",
        f"**{passed}/{len(results)} trường hợp đạt.**",
        f"Số ticket và lead do AI ghi trước khi xác nhận là **{ai_writes}**.", "",
        "| Câu hỏi | Công cụ kỳ vọng | Công cụ thực tế | Kết quả |",
        "| --- | --- | --- | --- |",
    ]
    for message, expected, tools, errors in results:
        cells = [
            message, ", ".join(expected) or "—", ", ".join(tools) or "—",
            " ".join(errors) if errors else "Đạt",
        ]
        body.append("| " + " | ".join(markdown_cell(cell) for cell in cells) + " |")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(body) + "\n", encoding="utf-8")
    print(f"Eval: {passed}/{len(results)} passed; {ai_writes} unconfirmed CRM writes")
    print(f"Report: {args.report}")
    return int(passed != len(results) or ai_writes != 0)


if __name__ == "__main__":
    raise SystemExit(main())
