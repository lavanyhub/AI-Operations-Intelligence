"""Writes an evidence-based report for each incident that has none."""
import os
import re
import sys
import time
from pathlib import Path
from typing import TypedDict

import psycopg
from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import llm  # noqa: E402
from heartbeat import CREATE as HEARTBEATS, beat  # noqa: E402

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS live_reports (
    incident_id integer PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    report      text NOT NULL
)
"""

PENDING = """
SELECT id, started_at FROM live_incidents i
 WHERE started_at < now() - interval '30 seconds'
   AND NOT EXISTS (SELECT 1 FROM live_reports r WHERE r.incident_id = i.id)
 ORDER BY id
"""


class State(TypedDict):
    facts: str
    text: str
    attempts: int
    ok: bool


OTHER_INCIDENTS = (" AND NOT EXISTS (SELECT 1 FROM live_incidents i WHERE i.id <> %(id)s AND p.event_time "
                   "BETWEEN i.started_at - interval '1 minute' AND coalesce(i.resolved_at, now()) + interval '1 minute')")


def get_facts(conn, started, incident_id):
    def rows(sql, begin, end, normal_only=False):
        where = (" FROM live_payments p WHERE event_time BETWEEN "
                 "%(t)s::timestamptz + %(a)s::interval AND %(t)s::timestamptz + %(b)s::interval")
        if normal_only:            # leave out earlier incidents, so "before" means normal traffic
            where += OTHER_INCIDENTS
        return conn.execute(sql.format(where),
                            {"t": started, "a": begin, "b": end, "id": incident_id}).fetchall()

    facts = []
    for label, begin, end, normal in [("Before the incident (earlier incidents left out)", "-11 minutes", "-1 minute", True),
                                      ("Around detection", "-1 minute", "30 seconds", False)]:
        total, failed = rows("SELECT count(*), count(*) FILTER (WHERE status='failed'){}",
                             begin, end, normal)[0]
        if total:
            facts.append(f"{label}: {failed} of {total} payments failed "
                         f"({100 * failed / total:.1f}%).")
        else:
            facts.append(f"{label}: no payment data.")

    for reason, count in rows("SELECT failure_reason, count(*){} AND status='failed' "
                              "GROUP BY 1 ORDER BY 2 DESC", "-1 minute", "30 seconds"):
        facts.append(f"Failures with reason {reason} around detection: {count}.")
    return "\n".join(facts)

def ask_model(facts):
    prompt = ("You are investigating a payment failure spike. Facts:\n" + facts +
              "\n\nWrite two short paragraphs with no lists: what the facts suggest, "
              "then what to check next. Use only these facts. Copy any number exactly "
              "and calculate nothing. Call causes possible, not proven. "
              "card_declined, insufficient_funds and expired_card are ordinary "
              "customer-side failures, not evidence of a system fault.")
    return llm.chat([{"role": "user", "content": prompt}], timeout=300).strip()


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def write(state):
    return {"text": ask_model(state["facts"]), "attempts": state["attempts"] + 1}


def check(state):
    return {"ok": numbers(state["text"]) <= numbers(state["facts"])}


def build_graph():
    graph = StateGraph(State)
    graph.add_node("write", write)
    graph.add_node("check", check)
    graph.add_edge(START, "write")
    graph.add_edge("write", "check")
    graph.add_conditional_edges(
        "check", lambda s: END if s["ok"] or s["attempts"] >= 2 else "write")
    return graph.compile()


def investigate(conn, incident_id, started):
    facts = get_facts(conn, started, incident_id)
    try:
        result = build_graph().invoke(
            {"facts": facts, "text": "", "attempts": 0, "ok": False})
        analysis = result["text"] if result["ok"] else (
            "The model's text contained unsupported numbers, so it was left out.")
    except OSError:
        analysis = (f"AI analysis is not available: the model ({llm.describe()}) could not be reached "
                    "or has no API key on this server. The evidence above was calculated by code.")
    report = f"INCIDENT {incident_id}\n\nEvidence:\n{facts}\n\nAnalysis:\n{analysis}"
    conn.execute("INSERT INTO live_reports (incident_id, report) VALUES (%s, %s)",
                 (incident_id, report))
    print(report, "\n")


def main():
    load_dotenv()
    with psycopg.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"), autocommit=True,
    ) as conn:
        conn.execute(CREATE_TABLE)
        conn.execute(HEARTBEATS)
        print("Investigator running. Ctrl+C to stop.")
        while True:
            beat(conn, "investigator", f"model {llm.describe()}")
            for incident_id, started in conn.execute(PENDING).fetchall():
                print(f"Investigating incident {incident_id}...")
                investigate(conn, incident_id, started)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInvestigator stopped.")