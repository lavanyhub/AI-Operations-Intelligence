"""Writes an evidence-based report for each incident that has none."""
import json
import os
import re
import time
import urllib.request
from typing import TypedDict

import psycopg
from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph

MODEL = "llama3.2"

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


def get_facts(conn, started):
    def rows(sql, begin, end):
        where = (" FROM live_payments WHERE event_time BETWEEN "
                 "%(t)s::timestamptz + %(a)s::interval AND %(t)s::timestamptz + %(b)s::interval")
        return conn.execute(sql.format(where), {"t": started, "a": begin, "b": end}).fetchall()

    facts = []
    for label, begin, end in [("Before the incident", "-11 minutes", "-1 minute"),
                              ("Around detection", "-1 minute", "30 seconds")]:
        total, failed = rows("SELECT count(*), count(*) FILTER (WHERE status='failed'){}",
                             begin, end)[0]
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
    body = json.dumps({"model": MODEL, "stream": False,
                       "messages": [{"role": "user", "content": prompt}]}).encode()

    url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)["message"]["content"].strip()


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
    facts = get_facts(conn, started)
    try:
        result = build_graph().invoke(
            {"facts": facts, "text": "", "attempts": 0, "ok": False})
        analysis = result["text"] if result["ok"] else (
            "The model's text contained unsupported numbers, so it was left out.")
    except OSError:
        analysis = "AI analysis is not available here. The model runs locally."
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
        print("Investigator running. Ctrl+C to stop.")
        while True:
            for incident_id, started in conn.execute(PENDING).fetchall():
                print(f"Investigating incident {incident_id}...")
                investigate(conn, incident_id, started)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInvestigator stopped.")