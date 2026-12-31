"""Live monitoring.

GET /live/status   last 60 seconds, a 30-minute chart, incidents with their reports, and whether
                   each background service is alive (judged from the data it produces)
GET /live          the old stand-alone page (the dashboard's Live tab replaces it)
"""
import os
from pathlib import Path

import psycopg
from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from psycopg.rows import dict_row

router = APIRouter()


def _connect():
    return psycopg.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"), row_factory=dict_row, connect_timeout=5)


def _exists(conn, table):
    return conn.execute("SELECT to_regclass(%s) AS t", (table,)).fetchone()["t"] is not None


@router.get("/live/status")
def live_status():
    out = {"total": 0, "failed": 0, "series": [], "incidents": [], "incident_count": 0,
           "services": [], "last_event_age_s": None}
    with _connect() as conn:
        if not _exists(conn, "live_payments"):
            return out
        out.update(conn.execute(
            "SELECT count(*) AS total, count(*) FILTER (WHERE status = 'failed') AS failed "
            "FROM live_payments WHERE event_time > now() - interval '60 seconds'").fetchone())
        out["series"] = conn.execute(
            "SELECT to_timestamp(floor(extract(epoch FROM event_time) / 30) * 30) AS t, count(*) AS total, "
            "count(*) FILTER (WHERE status = 'failed') AS failed FROM live_payments "
            "WHERE event_time > now() - interval '30 minutes' GROUP BY 1 ORDER BY 1").fetchall()
        age = conn.execute("SELECT extract(epoch FROM now() - max(event_time)) AS s FROM live_payments").fetchone()["s"]
        out["last_event_age_s"] = None if age is None else round(float(age), 1)
        if _exists(conn, "live_incidents"):
            report_join = ("LEFT JOIN live_reports r ON r.incident_id = i.id" if _exists(conn, "live_reports")
                           else "LEFT JOIN (SELECT NULL::int AS incident_id, NULL::text AS report, "
                                "NULL::timestamptz AS created_at) r ON false")
            out["incidents"] = conn.execute(
                "SELECT i.id, i.started_at, i.resolved_at, i.failure_rate, i.baseline_rate, i.events, "
                f"r.report, r.created_at AS report_at FROM live_incidents i {report_join} "
                "ORDER BY i.id DESC LIMIT 8").fetchall()
            out["incident_count"] = conn.execute("SELECT count(*) AS n FROM live_incidents").fetchone()["n"]
        beats = conn.execute("SELECT service, extract(epoch FROM now() - beat) AS age, note FROM heartbeats "
                             "ORDER BY service").fetchall() if _exists(conn, "heartbeats") else []
    fresh = out["last_event_age_s"] is not None and out["last_event_age_s"] < 30
    out["services"] = [{"service": "simulator", "ok": fresh,
                        "note": f"last event {out['last_event_age_s']} s ago" if out["last_event_age_s"] is not None else "no events yet"}]
    out["services"] += [{"service": b["service"], "ok": float(b["age"]) < 60, "note": b["note"],
                         "age_s": round(float(b["age"]))} for b in beats]
    return out


@router.get("/live", response_class=HTMLResponse)
def live_page():
    return (Path(__file__).parent / "live.html").read_text(encoding="utf-8")
