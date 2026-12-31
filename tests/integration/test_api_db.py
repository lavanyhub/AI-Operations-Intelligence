"""The whole API against a real PostgreSQL built by scripts/setup_database.py.
Runs in CI (INTEGRATION=1). Skipped on a laptop unless you set INTEGRATION=1."""
import os
import sys
from pathlib import Path

import pytest

if os.getenv("INTEGRATION") != "1":
    pytest.skip("integration tests need INTEGRATION=1 and a database", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
import investigate as iv  # noqa: E402

client = TestClient(app)


def get(path, **params):
    r = client.get(path, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_health_checks_the_database():
    assert get("/health")["database"] == "ok"


def test_monthly_numbers_cover_january_to_october():
    months = [r["month"] for r in get("/payments/failure-rate")]
    assert months[0] == "2026-01" and months[-1] == "2026-10"


def test_october_shows_the_planted_gateway_problem():
    reasons = get("/payments/failure-reasons")
    gw = {r["month"]: r["failed"] for r in reasons if r["failure_reason"] == "gateway_timeout"}
    assert gw.get("2026-10", 0) > 0 and gw.get("2026-09", 0) == 0


def test_code_sets_a_story_label_for_october_and_low_for_a_calm_month():
    raw = {"cancellations": get("/cancellations/monthly"), "linked": get("/cancellations/after-failed-payment"),
           "payments": get("/payments/failure-rate"), "reasons": get("/payments/failure-reasons"),
           "tickets": get("/tickets/by-category"), "incidents": get("/incidents")}
    october = iv.compute(raw, "2026-10")
    assert october["confidence"]["label"] in ("High", "Medium")
    assert october["payment_failures"]["gateway_timeout_this_month"] > 0
    assert iv.compute(raw, "2026-06")["confidence"]["label"] == "Low"


def test_document_search_finds_the_incident_report():
    hits = get("/documents/search", q="root cause of the payment gateway incident", limit=5)
    assert any("INC-007" in h["doc_path"] for h in hits)


def test_documents_by_month():
    assert any("2026_10" in d["doc_path"] for d in get("/documents/by-month", month="2026-10"))


def test_live_status_works_before_any_live_data():
    s = get("/live/status")
    assert "total" in s and isinstance(s["services"], list)


def test_audit_and_evaluation_lists():
    assert isinstance(get("/audit/runs"), list)
    assert isinstance(get("/evaluation"), list)


def test_profit_bridge_on_the_olist_sample():
    assert client.post("/datasets/sample").status_code == 200
    r = get("/datasets/olist/profit-bridge", before_start="2017-07-01", before_end="2017-12-31",
            after_start="2018-01-01", after_end="2018-06-30")
    parts = r["volume_effect"] + r["price_effect"] + r["cost_effect"]
    assert abs(parts - r["total_change"]) < 0.5           # the three effects add up to the total
    assert round(r["total_change"], 2) == 1234172.42      # the figure checked by hand earlier
