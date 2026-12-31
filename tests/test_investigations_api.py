"""The investigation endpoints, without running the agent or a database."""
import importlib
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def make_client(monkeypatch):
    def make(**env):
        for k in ["LIVE_RUNS", "DEMO_MODE", "MAX_RUNS_PER_DAY", "LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"]:
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        import backend.investigations as inv
        inv = importlib.reload(inv)
        monkeypatch.setattr(inv.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: None})())
        app = FastAPI()
        app.include_router(inv.router)
        return TestClient(app), inv
    return make


def test_config_reports_model_and_quota(make_client):
    client, _ = make_client(MAX_RUNS_PER_DAY="5")
    c = client.get("/investigations/config").json()
    assert c["live_runs"] is True and c["provider"] == "ollama"
    assert c["runs_left_today"] == 5 and c["max_runs_per_day"] == 5


def test_bad_month_is_rejected(make_client):
    client, _ = make_client()
    assert client.post("/investigations", json={"month": "October"}).status_code == 422


def test_runs_can_be_switched_off(make_client):
    client, _ = make_client(LIVE_RUNS="0")
    r = client.post("/investigations", json={"month": "2026-10"})
    assert r.status_code == 503
    assert client.get("/investigations/config").json()["live_runs"] is False


def test_hosted_model_without_key_does_not_start_runs(make_client):
    client, _ = make_client(LLM_PROVIDER="openai")
    assert client.post("/investigations", json={"month": "2026-10"}).status_code == 503


def test_daily_cap_and_one_run_at_a_time(make_client):
    client, inv = make_client(MAX_RUNS_PER_DAY="1")
    first = client.post("/investigations", json={"month": "2026-10"})
    assert first.status_code == 200
    busy = client.post("/investigations", json={"month": "2026-09"})
    assert busy.status_code == 409 and busy.json()["detail"]["id"] == first.json()["id"]
    inv._jobs[first.json()["id"]]["status"] = "done"
    capped = client.post("/investigations", json={"month": "2026-09"})
    assert capped.status_code == 429


def test_saved_reports_are_listed_after_a_restart(make_client):
    client, _ = make_client()
    saved = [r for r in client.get("/investigations").json() if r["saved"]]
    files = list((ROOT / "reports").glob("investigation_*_graph.md"))
    assert len(saved) == len(files)
    if saved:
        detail = client.get(f"/investigations/{saved[0]['id']}").json()
        assert detail["status"] == "done" and detail["report"]
