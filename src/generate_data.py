
import pandas as pd
import json
import random
import os
from datetime import datetime, timedelta

# Reproducible dataset
random.seed(42)

os.makedirs("data", exist_ok=True)

carriers = ["DHL", "FedEx", "BlueDart", "Delhivery"]
tiers = ["Enterprise", "Standard"]

base_date = datetime(2026, 12, 1)

# ==========================================
# 1. GENERATE ERP ORDERS
# ==========================================

orders = []

for i in range(1, 61):

    order_date = base_date + timedelta(days=random.randint(0, 10))
    promised_date = order_date + timedelta(days=random.randint(2, 5))

    carrier = random.choice(carriers)
    tier = random.choice(tiers)
    rate = random.choice([100, 150, 200, 250, 300])

    status = "Cancelled" if i in [12, 29] else "Active"

    # Create mixed date formats
    date_format = (
        order_date.strftime("%d-%m-%Y")
        if i % 2 == 0
        else order_date.strftime("%Y-%m-%d")
    )

    orders.append({
        "order_id": f"ORD{i:03d}",
        "order_date": date_format,
        "promised_delivery": promised_date.strftime("%Y-%m-%d"),
        "order_value": random.randint(1000, 10000),
        "customer_tier": tier,
        "carrier": "" if i in [8, 24] else carrier,
        "contracted_rate": rate,
        "order_status": status
    })


# ==========================================
# 2. GENERATE TRACKING EVENTS
# ==========================================

events = []

statuses = [
    "PickedUp",
    "InTransit",
    "OutForDelivery",
    "Delivered"
]

for i in range(1, 61):

    order_id = f"ORD{i:03d}"

    start = base_date + timedelta(days=random.randint(0, 10))

    for j, status in enumerate(statuses):

        # Six deliberately stalled shipments.
        # Their last update remains InTransit.
        if i in [5, 15, 25, 35, 45, 55] and j >= 2:
            break

        event_time = start + timedelta(hours=j * 18)

        # Create late deliveries for testing SLA breaches
        if i in [3, 9, 18, 27, 36, 48] and j == 3:
            event_time += timedelta(days=5)

        # Create out-of-order events
        if i % 10 == 0 and j == 3:
            event_time -= timedelta(hours=36)

        # Include Delayed status
        if i % 7 == 0 and j == 2:
            status = "Delayed"

        events.append({
            "event_id": f"EVT{i:03d}_{j+1}",
            "order_id": order_id,
            "status": status,
            "event_time": event_time.isoformat()
        })


# Duplicate webhook event IDs
events.append(events[4].copy())
events.append(events[19].copy())


# Orphan tracking records
for i in range(1, 4):

    events.append({
        "event_id": f"ORPHAN_EVT_{i}",
        "order_id": f"UNKNOWN{i}",
        "status": "InTransit",
        "event_time": (
            base_date + timedelta(days=i)
        ).isoformat()
    })


# ==========================================
# 3. GENERATE INVOICES
# ==========================================

invoices = []

for i in range(1, 61):

    order = orders[i - 1]

    rate = order["contracted_rate"]

    amount = rate + random.choice([
        -10, 0, 0, 20, 50, 100
    ])

    # Mixed amount formats, same currency
    if i % 2 == 0:
        currency_amount = f"${amount:.2f}"
    else:
        currency_amount = f"USD {amount:.2f}"

    invoices.append({
        "invoice_id": f"INV{i:03d}",
        "order_id": order["order_id"],
        "carrier": order["carrier"],
        "amount": currency_amount,
        "currency": "USD",
        "invoice_date": (
            base_date + timedelta(days=random.randint(0, 15))
        ).strftime("%Y-%m-%d")
    })


# Duplicate invoice
invoices.append(invoices[5].copy())


# Orphan invoice
invoices.append({
    "invoice_id": "INV_ORPHAN_001",
    "order_id": "UNKNOWN999",
    "carrier": "DHL",
    "amount": "$450.00",
    "currency": "USD",
    "invoice_date": "2026-12-20"
})


# ==========================================
# 4. SAVE DATASETS
# ==========================================

pd.DataFrame(orders).to_csv(
    "data/erp_orders.csv",
    index=False
)

with open("data/tracking_events.json", "w") as f:
    json.dump(events, f, indent=4)

with open("data/invoices.json", "w") as f:
    json.dump(invoices, f, indent=4)


# ==========================================
# 5. VERIFY DATA GENERATION
# ==========================================

print("\nDATA GENERATION SUCCESSFUL")
print("--------------------------")

print("ERP Orders:", len(orders))
print("Tracking Events:", len(events))
print("Invoices:", len(invoices))

print("\nIntentional data faults:")
print("- Duplicate tracking events: 2")
print("- Duplicate invoices: 1")
print("- Orphan tracking records: 3")
print("- Orphan invoices: 1")
print("- Missing carrier codes: 2")
print("- Mixed date formats: Yes")
print("- Mixed currency amount formats: Yes")
print("- Stalled shipments: 6")
print("- Deliberately late deliveries: 6")
print("- Out-of-order events: Yes")

print("\nAll files saved in the data folder.")
