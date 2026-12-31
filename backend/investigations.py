"""Runs the investigation agent as a background job and exposes it over HTTP.

POST /investigations          {"month": "2026-10"}  -> starts a run (one at a time)
GET  /investigations          -> every run, newest first (saved reports included)
GET  /investigations/config   -> which model is used and how many runs are left today
GET  /investigations/{id}     -> status, progress lines and, when finished, the report

The agent (scripts/investigate_graph.py) runs as a separate process. Its printed
progress lines are collected for the dashboard, and the finished report is read
from the file the agent saves in reports/. Saved reports are loaded at start-up,
so the history survives a restart.

Limits for a public site (settings):
    LIVE_RUNS       0 turns new runs off and only shows saved reports (default 1)
    MAX_RUNS_PER_DAY  cap on new runs per day, so a free model quota is not used up (default 20)
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent      # project folder (parent of backend/)
SCRIPT = ROOT / "scripts" / "investigate_graph.py"
REPORTS = ROOT / "reports"
MONTH_RE = re.compile(r"^20\d\d-(0[1-9]|1[0-2])$")

sys.path.insert(0, str(ROOT / "scripts"))
import llm  # noqa: E402

router = APIRouter()
_jobs = {}
_lock = threading.Lock()
_today = {"date": date.today().isoformat(), "count": 0}

LIVE_RUNS = os.getenv("LIVE_RUNS", os.getenv("DEMO_MODE") != "1" and "1" or "0") == "1"
MAX_RUNS_PER_DAY = int(os.getenv("MAX_RUNS_PER_DAY", "20"))


class StartRequest(BaseModel):
    month: str


def _parse_report(text):
    """Split the saved report file into report, checks line, run trace and facts."""
    report, _, rest = text.partition("\n\n---\nChecks after")
    result = {"report": report.strip(), "checks": None, "passed": None,
              "attempts": None, "trace": [], "facts": None}
    if not rest:
        return result
    checks_part, _, after = rest.partition("\n\nRun trace:\n")
    result["checks"] = ("Checks after" + checks_part).strip()
    result["passed"] = "Final report passed all checks." in checks_part
    m = re.match(r"\s*(\d+) attempt", checks_part)
    result["attempts"] = int(m.group(1)) if m else None
    trace_part, _, facts_part = after.partition("\n\nFacts used:\n")
    result["trace"] = [ln[2:] for ln in trace_part.splitlines() if ln.startswith("- ")]
    fm = re.search(r"```json\n(.*?)\n```", facts_part, re.S)
    if fm:
        try:
            result["facts"] = json.loads(fm.group(1))
        except ValueError:
            pass
    return result


def _new_job(month, status, started):
    return {"id": None, "month": month, "status": status, "started_at": started,
            "finished_at": None, "lines": [], "report": None, "checks": None,
            "passed": None, "attempts": None, "trace": [], "facts": None, "error": None,
            "model": None, "saved": False}


def _run(job):
    try:
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.setdefault("API_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}")
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SCRIPT), job["month"]],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace")
        for line in proc.stdout:
            if line.strip():
                job["lines"].append(line.rstrip())
        code = proc.wait()
        out = REPORTS / f"investigation_{job['month']}_graph.md"
        if code == 0 and out.exists() and out.stat().st_mtime >= job["started_at"] - 1:
            job.update(_parse_report(out.read_text(encoding="utf-8")))
            job["status"] = "done"
        else:
            job["status"] = "failed"
            job["error"] = "\n".join(job["lines"][-3:]) or f"The agent exited with code {code}."
    except Exception as exc:                      # e.g. python or the script not found
        job["status"] = "failed"
        job["error"] = str(exc)
    finally:
        job["finished_at"] = time.time()


def _runs_left():
    today = date.today().isoformat()
    if _today["date"] != today:
        _today.update(date=today, count=0)
    return max(0, MAX_RUNS_PER_DAY - _today["count"])


def _public(job):
    return dict(job, lines=list(job["lines"]))


@router.get("/investigations/config")
def investigation_config():
    return {"live_runs": LIVE_RUNS and llm.configured(), "model": llm.describe(),
            "provider": llm.provider(), "runs_left_today": _runs_left(),
            "max_runs_per_day": MAX_RUNS_PER_DAY}


@router.post("/investigations")
def start_investigation(req: StartRequest):
    if not MONTH_RE.match(req.month):
        raise HTTPException(422, "month must look like 2026-10")
    if not LIVE_RUNS or not llm.configured():
        raise HTTPException(503, "New runs are turned off on this server. Saved reports are listed on the right.")
    with _lock:
        running = next((j for j in _jobs.values() if j["status"] == "running"), None)
        if running:
            raise HTTPException(409, detail={
                "message": "An investigation is already running. Wait for it to finish.",
                "id": running["id"]})
        if _runs_left() == 0:
            raise HTTPException(429, f"The daily limit of {MAX_RUNS_PER_DAY} new runs is reached, so the free "
                                     "model quota is not used up. Saved reports are still available.")
        _today["count"] += 1
        job = _new_job(req.month, "running", time.time())
        job.update(id=uuid.uuid4().hex[:8], model=llm.describe())
        _jobs[job["id"]] = job
    threading.Thread(target=_run, args=(job,), daemon=True).start()
    return {"id": job["id"], "month": job["month"], "status": job["status"]}


@router.get("/investigations")
def list_investigations():
    return [{"id": j["id"], "month": j["month"], "status": j["status"], "saved": j["saved"],
             "passed": j["passed"], "started_at": j["started_at"], "finished_at": j["finished_at"]}
            for j in sorted(_jobs.values(), key=lambda j: j["started_at"], reverse=True)]


@router.get("/investigations/{job_id}")
def get_investigation(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, "No such investigation")
    return _public(job)


def _load_saved_runs():
    """The latest saved report for each month, so the history survives a restart."""
    for path in sorted(REPORTS.glob("investigation_*_graph.md")):
        month = path.name[len("investigation_"):-len("_graph.md")]
        if not MONTH_RE.match(month):
            continue
        saved = path.stat().st_mtime
        job = _new_job(month, "done", saved)
        job.update(id="saved-" + month, finished_at=saved, saved=True)
        job.update(_parse_report(path.read_text(encoding="utf-8")))
        _jobs[job["id"]] = job


_load_saved_runs()
