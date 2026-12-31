"""GET /evaluation: the saved accuracy results, one entry per model tested (scripts/evaluate.py)."""
import json
from pathlib import Path

from fastapi import APIRouter

REPORTS = Path(__file__).resolve().parent.parent / "reports"
router = APIRouter()


@router.get("/evaluation")
def evaluation():
    out = []
    for p in sorted(REPORTS.glob("evaluation_*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda r: r.get("run_at", ""), reverse=True)
