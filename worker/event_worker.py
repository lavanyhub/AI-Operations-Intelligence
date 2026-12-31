"""Reads payment events from Redis and saves them to PostgreSQL."""
import os

import psycopg
import redis
from dotenv import load_dotenv

from heartbeat import CREATE as HEARTBEATS, beat

STREAM = "payment_events"
GROUP = "payment_workers"
NAME = "worker-1"

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS live_payments (
    event_id       uuid PRIMARY KEY,
    customer_id    text NOT NULL,
    event_time     timestamptz NOT NULL,
    amount         numeric NOT NULL,
    status         text NOT NULL,
    failure_reason text
)
"""

INSERT = """
INSERT INTO live_payments
VALUES (%(event_id)s, %(customer_id)s, %(event_time)s,
        %(amount)s, %(status)s, %(failure_reason)s)
ON CONFLICT (event_id) DO NOTHING
"""


def main():
    load_dotenv()
    r = redis.Redis(host=os.getenv("REDIS_HOST", "localhost"), port=6379, decode_responses=True)
    try:
        r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except redis.ResponseError as error:
        if "BUSYGROUP" not in str(error):  # group already exists: fine
            raise

    with psycopg.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"), connect_timeout=10,
    ) as conn:
        conn.execute(CREATE_TABLE)
        conn.execute(HEARTBEATS)
        conn.commit()
        print(f"Connected to database on {os.getenv('DB_HOST')}. Ctrl+C to stop.")

        last_id = "0"  # first: events delivered earlier but never confirmed
        saved = 0
        while True:
            reply = r.xreadgroup(GROUP, NAME, {STREAM: last_id},
                                 count=100, block=2000)
            messages = reply[0][1] if reply else []
            beat(conn, "stream worker", f"{saved} events saved")
            conn.commit()
            if not messages:
                last_id = ">"  # old ones are done, now read new events
                continue
            with conn.cursor() as cur:
                cur.executemany(INSERT, [event for _, event in messages])
            conn.commit()                                     # save first
            r.xack(STREAM, GROUP, *[mid for mid, _ in messages])  # then confirm
            saved += len(messages)
            print(f"processed={saved}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWorker stopped.")