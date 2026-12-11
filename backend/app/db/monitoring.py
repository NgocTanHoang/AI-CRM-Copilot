"""Queries for trace retrieval and monitoring dashboards."""
import json
import math
from collections import Counter
from app.db.sqlite import connect


def decode(row):
    item = dict(row)
    item["steps"] = json.loads(item["steps_json"])
    return item


class Monitor:
    def __init__(self,path):
        self.path = path

    def logs(self, provider=None, tool=None, status=None, flagged=False, limit=100):
        with connect(self.path,readonly=True) as db:
            return [decode(row) for row in db.execute("""SELECT * FROM chat_logs WHERE
                (? IS NULL OR provider=?) AND (? IS NULL OR tool_called=?) AND (? IS NULL OR status=?)
                AND (?=0 OR user_feedback=-1 OR hallucination_label='hallucinated')
                ORDER BY id DESC LIMIT ?""",(provider,provider,tool,tool,status,status,flagged,limit))]

    def detail(self, ident):
        with connect(self.path,readonly=True) as db:
            row = db.execute("SELECT * FROM chat_logs WHERE CAST(id AS TEXT)=? OR trace_id=?",(ident,ident)).fetchone()
            return decode(row) if row else None

    def aggregate(self):
        with connect(self.path,readonly=True) as db:
            rows = [dict(r) for r in db.execute("""SELECT provider, tool_called, latency_ms,
                estimated_cost_usd,status,created_at FROM chat_logs""")]
        total = len(rows)
        latency = sorted(row["latency_ms"] or 0 for row in rows)
        volume = Counter((row["created_at"][:10],row["provider"] or "unknown") for row in rows)
        groups = {}
        for row in rows:
            groups.setdefault(row["provider"] or "unknown",[]).append(row)
        providers = [{"provider":p,"requests":len(group),
                      "avg_latency_ms":sum(r["latency_ms"] or 0 for r in group)/len(group),
                      "success_rate":sum(r["status"]=="success" for r in group)/len(group),
                      "estimated_cost_usd":sum(r["estimated_cost_usd"] or 0 for r in group)}
                     for p,group in sorted(groups.items())]
        return {"total_requests":total,"avg_latency_ms":sum(latency)/(total or 1),
                "p95_latency_ms":latency[math.ceil(total*.95)-1] if total else 0,
                "success_rate":sum(row["status"]=="success" for row in rows)/(total or 1),
                "estimated_cost_usd":sum(row["estimated_cost_usd"] or 0 for row in rows),
                "request_volume":[{"date":date,"provider":provider,"requests":count}
                                  for (date,provider),count in sorted(volume.items())],
                "tool_distribution":dict(Counter(row["tool_called"] or "none" for row in rows)),
                "providers":providers}

    def feedback(self, ident, user_id, vote, note):
        with connect(self.path) as db:
            return bool(db.execute("""UPDATE chat_logs SET user_feedback=?,feedback_note=?
                WHERE id=? AND user_id=?""",(vote,note,ident,user_id)).rowcount)

    def evaluate(self, ident, label, note):
        with connect(self.path) as db:
            return bool(db.execute("UPDATE chat_logs SET hallucination_label=?,evaluation_note=? WHERE id=?",
                                   (label,note,ident)).rowcount)
