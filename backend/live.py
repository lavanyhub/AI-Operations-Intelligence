"""Live monitoring page: http://127.0.0.1:8000/live"""
import os
from pathlib import Path

import psycopg
from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from psycopg.rows import dict_row

router = APIRouter()


@router.get("/live/status")
def live_status():
    with psycopg.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"), row_factory=dict_row,
    ) as conn:
        recent = conn.execute(
            "SELECT count(*) AS total, "
            "count(*) FILTER (WHERE status = 'failed') AS failed "
            "FROM live_payments WHERE event_time > now() - interval '60 seconds'"
        ).fetchone()
        incidents = conn.execute(
            "SELECT i.id, i.started_at, i.resolved_at, r.report "
            "FROM live_incidents i LEFT JOIN live_reports r ON r.incident_id = i.id "
            "ORDER BY i.id DESC LIMIT 5"
        ).fetchall()
    return {**recent, "incidents": incidents}


@router.get("/live", response_class=HTMLResponse)
def live_page():
    return (Path(__file__).parent / "live.html").read_text(encoding="utf-8")
