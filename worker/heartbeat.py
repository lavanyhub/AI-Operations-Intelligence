"""Each background service calls beat() on every loop, so the dashboard can show which one stopped."""

CREATE = """
CREATE TABLE IF NOT EXISTS heartbeats (
    service text PRIMARY KEY,
    beat    timestamptz NOT NULL,
    note    text
)
"""


def beat(conn, service, note=""):
    try:
        conn.execute("INSERT INTO heartbeats (service, beat, note) VALUES (%s, now(), %s) "
                     "ON CONFLICT (service) DO UPDATE SET beat = now(), note = excluded.note",
                     (service, note[:200]))
    except Exception as exc:          # monitoring must never stop the real work
        print(f"[heartbeat] could not record: {exc}")
