"""Checks live payments every 10 seconds and records failure spikes."""
import math
import os
import time

from heartbeat import CREATE as HEARTBEATS, beat

import psycopg
from dotenv import load_dotenv

DEFAULT_BASELINE = 0.021  # normal failure rate, used until there is history
MIN_EVENTS = 50

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS live_incidents (
    id            serial PRIMARY KEY,
    started_at    timestamptz NOT NULL DEFAULT now(),
    resolved_at   timestamptz,
    failure_rate  numeric NOT NULL,
    baseline_rate numeric NOT NULL,
    events        integer NOT NULL
)
"""

COUNTS = "SELECT count(*), count(*) FILTER (WHERE status = 'failed') FROM live_payments p"

RECENT = COUNTS + " WHERE event_time > now() - interval '60 seconds'"

# the past hour, leaving out the latest 2 minutes and earlier incidents
HISTORY = COUNTS + """
 WHERE event_time BETWEEN now() - interval '1 hour' AND now() - interval '2 minutes'
   AND NOT EXISTS (
       SELECT 1 FROM live_incidents i
        WHERE p.event_time BETWEEN i.started_at - interval '1 minute'
              AND coalesce(i.resolved_at, now()) + interval '1 minute')
"""


def threshold(baseline, total):
    """Highest failure rate we still treat as normal."""
    spread = math.sqrt(baseline * (1 - baseline) / total)
    return max(baseline + 4 * spread, 2 * baseline)


def is_spike(failed, total, baseline):
    return total >= MIN_EVENTS and failed / total > threshold(baseline, total)


def check(conn):
    total, failed = conn.execute(RECENT).fetchone()
    if total < MIN_EVENTS:
        print(f"waiting for events ({total} in the last minute)")
        beat(conn, "detector", f"waiting for events ({total} in the last minute)")
        return
    past_total, past_failed = conn.execute(HISTORY).fetchone()
    baseline = DEFAULT_BASELINE
    if past_total >= 500:
        baseline = max(past_failed / past_total, 0.005)

    rate = failed / total
    spike = is_spike(failed, total, baseline)
    open_id = conn.execute(
        "SELECT id FROM live_incidents WHERE resolved_at IS NULL").fetchone()
    print(f"failure rate {rate:.1%} (normal {baseline:.1%}, "
          f"limit {threshold(baseline, total):.1%})")
    beat(conn, "detector", f"failure rate {rate:.1%}, normal {baseline:.1%}")

    if spike and not open_id:
        new_id = conn.execute(
            "INSERT INTO live_incidents (failure_rate, baseline_rate, events) "
            "VALUES (%s, %s, %s) RETURNING id",
            (rate, baseline, total)).fetchone()[0]
        print(f"*** INCIDENT {new_id} OPENED ***")
    elif open_id and not spike:
        conn.execute("UPDATE live_incidents SET resolved_at = now() WHERE id = %s",
                     open_id)
        print(f"*** INCIDENT {open_id[0]} RESOLVED ***")


def main():
    load_dotenv()
    with psycopg.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"), autocommit=True,
    ) as conn:
        conn.execute(CREATE_TABLE)
        conn.execute(HEARTBEATS)
        print("Detector running. Ctrl+C to stop.")
        while True:
            conn.execute("DELETE FROM live_payments "
                         "WHERE event_time < now() - interval '1 day'")
            check(conn)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDetector stopped.")