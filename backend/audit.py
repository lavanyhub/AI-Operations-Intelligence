"""Audit trail over HTTP: every investigation run, with what the model was given and every attempt.

GET /audit/runs            one summary row per run, newest first
GET /audit/runs/{run_id}   the full record
"""
import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException

AUDIT = Path(__file__).resolve().parent.parent / "reports" / "audit"
RUN_ID = re.compile(r"^[0-9A-Za-z_-]{6,60}$")
router = APIRouter()


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@router.get("/audit/runs")
def audit_runs():
    rows = []
    for p in AUDIT.glob("audit_*.json"):
        r = _read(p)
        if not r:
            continue
        final = r.get("final", {})
        rows.append({
            "run_id": r.get("run_id"), "month": r.get("month"), "saved_at": r.get("saved_at"),
            "model": r.get("model"), "confidence": (r.get("confidence") or {}).get("label"),
            "attempts": final.get("attempts_used"), "passed": final.get("passed_all_checks"),
            "excerpts": len(r.get("excerpts_given_to_model") or []),
            "commit": (r.get("code_version") or {}).get("git_commit"),
        })
    return sorted(rows, key=lambda x: x["saved_at"] or "", reverse=True)


@router.get("/audit/runs/{run_id}")
def audit_run(run_id: str):
    if not RUN_ID.match(run_id):
        raise HTTPException(422, "bad run id")
    r = _read(AUDIT / f"audit_{run_id}.json")
    if not r:
        raise HTTPException(404, "No such run")
    return r
