"""Builds the whole NovaFlow database in one command, on a laptop or a server.

    python scripts/setup_database.py            # only does what is missing
    python scripts/setup_database.py --force    # reloads everything

Steps, each skipped if it is already done:
  1. wait until PostgreSQL answers
  2. generate the six CSV files (seed 42, so the data is the same everywhere)
  3. create the six tables and load the CSVs with COPY
  4. write the company documents
  5. embed the documents for search (table document_chunks)
This replaces loading the CSVs by hand in pgAdmin.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "data" / "documents"
CUSTOMERS = os.getenv("NUM_CUSTOMERS", "50000")
load_dotenv(ROOT / ".env")

TABLES = {
    "customers": """customer_id varchar PRIMARY KEY, name varchar, industry varchar, country varchar,
                    company_size integer, signup_date date""",
    "subscriptions": """subscription_id varchar PRIMARY KEY, customer_id varchar, plan varchar, start_date date,
                        end_date date, status varchar, monthly_price integer""",
    "payments": """payment_id varchar PRIMARY KEY, customer_id varchar, date date, amount integer,
                   status varchar, failure_reason varchar""",
    "support_tickets": """ticket_id varchar PRIMARY KEY, customer_id varchar, created_at timestamp,
                          category varchar, priority varchar, description text, status varchar""",
    "product_events": """event_id varchar PRIMARY KEY, customer_id varchar, timestamp timestamp,
                         event_type varchar, product varchar""",
    "incidents": """incident_id varchar PRIMARY KEY, start_time timestamp, end_time timestamp,
                    service varchar, severity varchar, description text""",
}
INDEXES = [
    "CREATE INDEX IF NOT EXISTS payments_date ON payments (date)",
    "CREATE INDEX IF NOT EXISTS payments_customer ON payments (customer_id, status, date)",
    "CREATE INDEX IF NOT EXISTS subscriptions_end ON subscriptions (status, end_date)",
    "CREATE INDEX IF NOT EXISTS tickets_created ON support_tickets (created_at)",
]


def connect(**kw):
    return psycopg.connect(host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT", "5432"),
                           dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
                           password=os.getenv("DB_PASSWORD"), connect_timeout=5, **kw)


def wait_for_db(seconds=90):
    end = time.time() + seconds
    while True:
        try:
            with connect():
                return
        except psycopg.OperationalError:
            if time.time() > end:
                raise
            print("waiting for PostgreSQL...", flush=True)
            time.sleep(3)


def rows(conn, table):
    exists = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] if exists else 0


def run(*args):
    print("$ python", " ".join(args), flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def load_tables(conn, force):
    if not force and all(rows(conn, t) for t in TABLES):
        print("tables: already loaded", flush=True)
        return
    if force or not (RAW / "product_events.csv").exists():
        run("scripts/generate_data.py", CUSTOMERS)
    for table, cols in TABLES.items():
        t0 = time.time()
        conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.execute(f"CREATE TABLE {table} ({cols})")
        with conn.cursor().copy(f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER true)") as copy, \
                open(RAW / f"{table}.csv", "rb") as f:
            while chunk := f.read(1 << 20):
                copy.write(chunk)
        conn.commit()
        print(f"tables: {table} {rows(conn, table):,} rows ({time.time() - t0:.0f} s)", flush=True)
    for sql in INDEXES:
        conn.execute(sql)
    conn.commit()


def main():
    force = "--force" in sys.argv
    wait_for_db()
    with connect() as conn:
        load_tables(conn, force)
        if force or not any(DOCS.rglob("*.md")):
            run("scripts/generate_documents.py")
        if force or not rows(conn, "document_chunks"):
            run("scripts/index_documents.py")
        else:
            print("documents: already indexed", flush=True)
    print("Database ready.", flush=True)


if __name__ == "__main__":
    main()
