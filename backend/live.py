"""Live monitoring page: http://127.0.0.1:8000/live"""
import os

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


PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NovaFlow Live</title>
<style>
 body { font-family: sans-serif; max-width: 760px; margin: 2rem auto; padding: 0 1rem; }
 #rate { font-size: 3rem; margin: 0; }
 pre { white-space: pre-wrap; border: 1px solid #999; border-radius: 8px; padding: 1rem; }
</style>
<h1>NovaFlow: live payments</h1>
<p>Failure rate, last 60 seconds</p>
<p id="rate">-</p>
<p id="count"></p>
<h2>Recent incidents</h2>
<div id="list">None yet.</div>
<script>
async function refresh() {
  try {
    const res = await fetch("/live/status");
    if (!res.ok) throw new Error();
    const data = await res.json();
    document.getElementById("rate").textContent =
      data.total ? (100 * data.failed / data.total).toFixed(1) + "%" : "-";
    document.getElementById("count").textContent =
      data.failed + " failed of " + data.total + " payments";
    const boxes = data.incidents.map(i => {
      const box = document.createElement("pre");
      box.textContent = "Incident " + i.id + " - " +
        (i.resolved_at ? "RESOLVED" : "OPEN") + " - started " +
        new Date(i.started_at).toLocaleString() + "\\n\\n" +
        (i.report || "Report not ready yet.");
      return box;
    });
    if (boxes.length) document.getElementById("list").replaceChildren(...boxes);
  } catch {
    document.getElementById("count").textContent = "Cannot reach the server.";
  }
}
refresh();
setInterval(refresh, 5000);
</script>
"""


@router.get("/live", response_class=HTMLResponse)
def live_page():
    return PAGE