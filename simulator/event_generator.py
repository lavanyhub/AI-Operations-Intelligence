"""Sends fake payment events into a Redis Stream.

python simulator/event_generator.py             normal traffic
python simulator/event_generator.py incident    gateway failure
python simulator/event_generator.py auto        normal, with a short outage every 30 minutes
"""
import os
import random
import sys
import time
import uuid
from datetime import datetime, timezone

import redis

STREAM = "payment_events"
OUTAGE_EVERY = int(os.getenv("OUTAGE_EVERY", "1800"))      # seconds between simulated outages
OUTAGE_SECONDS = int(os.getenv("OUTAGE_SECONDS", "120"))   # how long each outage lasts


def make_event(incident):
    failure_rate = 0.40 if incident else 0.021  # same rates as generate_data.py
    failed = random.random() < failure_rate
    reason = ""
    if failed:
        if incident and random.random() < 0.8:
            reason = "gateway_timeout"
        else:
            reason = random.choice(
                ["card_declined", "insufficient_funds", "expired_card"])
    return {
        "event_id": str(uuid.uuid4()),
        "customer_id": f"C{random.randint(1, 50000):05d}",
        "event_time": datetime.now(timezone.utc).isoformat(),
        "amount": random.choice([199, 499, 1499]),
        "status": "failed" if failed else "success",
        "failure_reason": reason,
    }


def main():
    incident = "incident" in sys.argv[1:]
    r = redis.Redis(host=os.getenv("REDIS_HOST", "localhost"), port=6379, decode_responses=True)
    print(f"Sending {'INCIDENT' if incident else 'normal'} events. Ctrl+C to stop.")
    sent = failed = 0
    try:
        while True:
            event = make_event(incident or ("auto" in sys.argv and
                                           time.time() % OUTAGE_EVERY >= OUTAGE_EVERY - OUTAGE_SECONDS))
            r.xadd(STREAM, event, maxlen=100_000)  # cap the stream's size
            sent += 1
            failed += event["status"] == "failed"
            if sent % 50 == 0:
                print(f"sent={sent}  failed={failed} ({100 * failed / sent:.1f}%)")
            time.sleep(0.1)  # about 10 events per second
    except KeyboardInterrupt:
        print(f"\nStopped after {sent} events.")


if __name__ == "__main__":
    main()