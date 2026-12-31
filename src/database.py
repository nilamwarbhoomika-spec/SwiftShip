
import sqlite3
import pandas as pd
import json
import os
import re
from datetime import datetime

# Project paths
os.makedirs("outputs", exist_ok=True)

DB_PATH = "outputs/swiftship.db"

# Connect to database
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Create tables
cursor.executescript("""
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    order_date TEXT NOT NULL,
    promised_delivery TEXT NOT NULL,
    order_value REAL,
    customer_tier TEXT,
    carrier TEXT,
    contracted_rate REAL,
    order_status TEXT
);

CREATE TABLE IF NOT EXISTS tracking_events (
    event_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    status TEXT,
    event_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    carrier TEXT,
    amount REAL NOT NULL,
    currency TEXT,
    invoice_date TEXT
);

CREATE TABLE IF NOT EXISTS quarantine (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    record_id TEXT,
    raw_record TEXT,
    reason TEXT,
    created_at TEXT
);
""")

# Remove previously accumulated duplicate quarantine entries
cursor.execute("""
    DELETE FROM quarantine
    WHERE id NOT IN (
        SELECT MIN(id)
        FROM quarantine
        GROUP BY source, record_id, reason
    )
""")

# Enforce uniqueness at database level
cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_quarantine_unique
    ON quarantine(source, record_id, reason)
""")

conn.commit()


# Quarantine invalid records safely
def quarantine_record(source, record_id, record, reason):

    cursor.execute("""
        INSERT OR IGNORE INTO quarantine
        (source, record_id, raw_record, reason, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        source,
        str(record_id),
        json.dumps(record),
        reason,
        datetime.now().isoformat()
    ))


# Parse mixed date formats
def parse_date(value):

    value = str(value).strip()

    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError(f"Invalid date format: {value}")


# Parse invoice amounts
def parse_amount(value):

    cleaned = re.sub(r"[^0-9.-]", "", str(value))

    try:
        amount = float(cleaned)
    except ValueError:
        raise ValueError(f"Invalid invoice amount: {value}")

    if amount < 0:
        raise ValueError(f"Negative invoice amount: {value}")

    return amount


# ---------------------------------
# 1. LOAD ERP ORDERS
# ---------------------------------

orders_df = pd.read_csv(
    "data/erp_orders.csv",
    dtype=str,
    keep_default_na=False
)

for _, row in orders_df.iterrows():

    record = row.to_dict()

    try:
        order_id = record["order_id"].strip()

        if not order_id:
            raise ValueError("Missing order ID")

        order_date = parse_date(record["order_date"])
        promised_date = parse_date(record["promised_delivery"])

        if not record["contracted_rate"]:
            raise ValueError("Missing contracted rate")

        cursor.execute("""
            INSERT OR IGNORE INTO orders
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            order_id,
            order_date,
            promised_date,
            float(record["order_value"]),
            record["customer_tier"],
            record["carrier"].strip(),
            float(record["contracted_rate"]),
            record["order_status"]
        ))

        if not record["carrier"].strip():
            quarantine_record(
                "ERP",
                order_id,
                record,
                "Missing carrier code"
            )

    except Exception as e:

        quarantine_record(
            "ERP",
            record.get("order_id", "UNKNOWN"),
            record,
            str(e)
        )


# ---------------------------------
# 2. LOAD TRACKING EVENTS
# ---------------------------------

with open("data/tracking_events.json", "r") as f:
    events = json.load(f)

for record in events:

    try:
        event_id = str(record["event_id"]).strip()
        order_id = str(record["order_id"]).strip()

        if not event_id:
            raise ValueError("Missing event ID")

        if not order_id:
            raise ValueError("Missing order ID")

        event_time = parse_date(record["event_time"])

        cursor.execute("""
            INSERT OR IGNORE INTO tracking_events
            VALUES (?, ?, ?, ?)
        """, (
            event_id,
            order_id,
            record["status"],
            event_time
        ))

    except Exception as e:

        quarantine_record(
            "TRACKING",
            record.get("event_id", "UNKNOWN"),
            record,
            str(e)
        )


# ---------------------------------
# 3. LOAD INVOICES
# ---------------------------------

with open("data/invoices.json", "r") as f:
    invoices = json.load(f)

for record in invoices:

    try:
        invoice_id = str(record["invoice_id"]).strip()
        order_id = str(record["order_id"]).strip()

        if not invoice_id:
            raise ValueError("Missing invoice ID")

        if not order_id:
            raise ValueError("Missing order ID")

        amount = parse_amount(record["amount"])
        invoice_date = parse_date(record["invoice_date"])

        cursor.execute("""
            INSERT OR IGNORE INTO invoices
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            invoice_id,
            order_id,
            record["carrier"],
            amount,
            record["currency"],
            invoice_date
        ))

    except Exception as e:

        quarantine_record(
            "BILLING",
            record.get("invoice_id", "UNKNOWN"),
            record,
            str(e)
        )


# ---------------------------------
# 4. COMMIT AND VERIFY
# ---------------------------------

conn.commit()

print("\nDATABASE INGESTION SUCCESSFUL")
print("--------------------------------")

for table in ["orders", "tracking_events", "invoices", "quarantine"]:

    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    count = cursor.fetchone()[0]

    print(f"{table}: {count} records")

print("\nDatabase saved at:", DB_PATH)

conn.close()
