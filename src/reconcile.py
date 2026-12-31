
import sqlite3
import pandas as pd
import json
import os

# ==========================================
# CONFIGURATION
# ==========================================

DB_PATH = "outputs/swiftship.db"
OUTPUT_DIR = "outputs"

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Fixed date for reproducible analysis
AS_OF = pd.Timestamp("2026-12-31 12:00:00")

conn = sqlite3.connect(DB_PATH)

orders = pd.read_sql_query("SELECT * FROM orders", conn)
tracking = pd.read_sql_query("SELECT * FROM tracking_events", conn)
invoices = pd.read_sql_query("SELECT * FROM invoices", conn)
quarantine = pd.read_sql_query("SELECT * FROM quarantine", conn)

exceptions = []


# ==========================================
# 1. PREPARE DATA
# ==========================================

orders["order_date"] = pd.to_datetime(orders["order_date"])
orders["promised_delivery"] = pd.to_datetime(
    orders["promised_delivery"]
)

tracking["event_time"] = pd.to_datetime(
    tracking["event_time"]
)

invoices["invoice_date"] = pd.to_datetime(
    invoices["invoice_date"]
)

tracking = tracking.sort_values("event_time")


# ==========================================
# 2. EXCEPTION GENERATION FUNCTION
# ==========================================

def add_exception(
    order_id,
    exception_type,
    carrier,
    tier,
    amount,
    description,
    details
):

    exceptions.append({
        "order_id": order_id,
        "exception_type": exception_type,
        "carrier": carrier if carrier else "Unknown",
        "customer_tier": tier if tier else "Unknown",
        "amount_at_risk_usd": round(float(amount), 2),
        "description": description,
        "details": json.dumps(details, default=str)
    })


# ==========================================
# 3. SLA BREACH DETECTION
# ==========================================

for _, order in orders.iterrows():

    order_id = order["order_id"]

    # Ignore cancelled orders
    if order["order_status"] == "Cancelled":
        continue

    events = tracking[
        tracking["order_id"] == order_id
    ].sort_values("event_time")

    delivered = events[
        events["status"] == "Delivered"
    ]

    # Case 1: Shipment has been delivered
    if not delivered.empty:

        # Use the actual Delivered event timestamp
        delivery_time = delivered["event_time"].max()

        # Compare calendar dates, not midnight timestamps
        if delivery_time.date() > order["promised_delivery"].date():

            add_exception(
                order_id,
                "SLA Breach",
                order["carrier"],
                order["customer_tier"],
                order["order_value"],
                "Shipment delivered after promised delivery date. Order value is an exposure proxy, not a contractual penalty.",
                {
                    "promised_delivery": order["promised_delivery"],
                    "actual_delivery": delivery_time,
                    "order_value": order["order_value"]
                }
            )

    # Case 2: Shipment has not been delivered
    else:

        if AS_OF.date() > order["promised_delivery"].date():

            last_update = (
                events["event_time"].max()
                if not events.empty else None
            )

            add_exception(
                order_id,
                "SLA Breach",
                order["carrier"],
                order["customer_tier"],
                order["order_value"],
                "Shipment remains undelivered after promised delivery date. Order value is an exposure proxy.",
                {
                    "promised_delivery": order["promised_delivery"],
                    "last_update": last_update,
                    "order_value": order["order_value"]
                }
            )


# ==========================================
# 4. BILLING OVERCHARGE DETECTION
# ==========================================

for _, invoice in invoices.iterrows():

    order_id = invoice["order_id"]

    matching_order = orders[
        orders["order_id"] == order_id
    ]

    # Ignore orphan invoices here.
    # They are handled separately below.
    if matching_order.empty:
        continue

    order = matching_order.iloc[0]

    # Only compare amounts in USD
    if invoice["currency"] != "USD":
        continue

    # Case 1: Invoice for cancelled shipment
    if order["order_status"] == "Cancelled":

        add_exception(
            order_id,
            "Billing Overcharge",
            invoice["carrier"],
            order["customer_tier"],
            invoice["amount"],
            "Invoice raised for a cancelled shipment.",
            {
                "invoice_id": invoice["invoice_id"],
                "invoice_amount": invoice["amount"],
                "order_status": "Cancelled"
            }
        )

        continue

    # Case 2: Compare invoice against contracted rate
    contracted_rate = float(order["contracted_rate"])

    overcharge = float(invoice["amount"]) - contracted_rate

    # Allow a tolerance of USD 5
    if overcharge > 5:

        add_exception(
            order_id,
            "Billing Overcharge",
            invoice["carrier"],
            order["customer_tier"],
            overcharge,
            "Invoice exceeds contracted rate by more than USD 5.",
            {
                "invoice_id": invoice["invoice_id"],
                "invoice_amount": invoice["amount"],
                "contracted_rate": contracted_rate,
                "overcharge": overcharge
            }
        )


# ==========================================
# 5. STALLED SHIPMENT DETECTION
# ==========================================

for _, order in orders.iterrows():

    order_id = order["order_id"]

    # Cancelled orders are excluded
    if order["order_status"] == "Cancelled":
        continue

    events = tracking[
        tracking["order_id"] == order_id
    ].sort_values("event_time")

    if events.empty:
        continue

    latest = events.iloc[-1]

    # Check shipments whose latest status is InTransit
    if latest["status"] == "InTransit":

        hours_stalled = (
            AS_OF - latest["event_time"]
        ).total_seconds() / 3600

        if hours_stalled > 48:

            add_exception(
                order_id,
                "Stalled Shipment",
                order["carrier"],
                order["customer_tier"],
                order["order_value"],
                "No tracking update for more than 48 hours while shipment is InTransit. Order value is an exposure proxy.",
                {
                    "last_status": latest["status"],
                    "last_update": latest["event_time"],
                    "hours_without_update": round(
                        hours_stalled, 2
                    )
                }
            )


# ==========================================
# 6. ORPHAN / CONFLICT DETECTION
# ==========================================

# A. Orphan tracking records

for _, event in tracking.iterrows():

    matching_order = orders[
        orders["order_id"] == event["order_id"]
    ]

    if matching_order.empty:

        add_exception(
            event["order_id"],
            "Orphan / Conflict",
            "Unknown",
            "Unknown",
            0,
            "Tracking record has no matching ERP order.",
            {
                "event_id": event["event_id"],
                "status": event["status"],
                "event_time": event["event_time"]
            }
        )


# B. Orphan invoices

for _, invoice in invoices.iterrows():

    matching_order = orders[
        orders["order_id"] == invoice["order_id"]
    ]

    if matching_order.empty:

        add_exception(
            invoice["order_id"],
            "Orphan / Conflict",
            invoice["carrier"],
            "Unknown",
            invoice["amount"],
            "Invoice has no matching ERP order.",
            {
                "invoice_id": invoice["invoice_id"],
                "invoice_amount": invoice["amount"]
            }
        )


# C. Missing carrier codes

for _, order in orders.iterrows():

    if not str(order["carrier"]).strip():

        add_exception(
            order["order_id"],
            "Orphan / Conflict",
            "Unknown",
            order["customer_tier"],
            0,
            "ERP order is missing carrier code.",
            {
                "order_id": order["order_id"]
            }
        )


# ==========================================
# 7. GENERATE EXCEPTION CSV
# ==========================================

columns = [
    "order_id",
    "exception_type",
    "carrier",
    "customer_tier",
    "amount_at_risk_usd",
    "description",
    "details"
]

exception_df = pd.DataFrame(
    exceptions,
    columns=columns
)

exception_df.to_csv(
    f"{OUTPUT_DIR}/exceptions.csv",
    index=False
)


# ==========================================
# 8. FINANCIAL SUMMARY
# ==========================================

exception_types = [
    "SLA Breach",
    "Billing Overcharge",
    "Stalled Shipment",
    "Orphan / Conflict"
]

summary = {}

for exception_type in exception_types:

    subset = exception_df[
        exception_df["exception_type"] == exception_type
    ]

    summary[exception_type] = {
        "count": int(len(subset)),
        "amount_at_risk_usd": round(
            float(subset["amount_at_risk_usd"].sum()),
            2
        )
    }


# ==========================================
# 9. CARRIER BREAKDOWN
# ==========================================

carrier_summary = (
    exception_df.groupby("carrier")[
        "amount_at_risk_usd"
    ].sum().round(2).to_dict()
)


# ==========================================
# 10. TOP THREE PRIORITY FIXES
# ==========================================

ranked_fixes = sorted(
    summary.items(),
    key=lambda item: item[1]["amount_at_risk_usd"],
    reverse=True
)

top_three = []

for name, values in ranked_fixes[:3]:

    top_three.append({
        "exception_type": name,
        "amount_at_risk_usd": values["amount_at_risk_usd"],
        "record_count": values["count"]
    })


# ==========================================
# 11. TOTAL FINANCIAL EXPOSURE
# ==========================================

total_exposure = round(
    float(exception_df["amount_at_risk_usd"].sum()),
    2
)


# ==========================================
# 12. SAVE FINANCIAL SUMMARY
# ==========================================

result = {
    "analysis_date": str(AS_OF),

    "total_gross_exposure_usd": total_exposure,

    "exception_summary": summary,

    "carrier_summary": carrier_summary,

    "top_three_fixes": top_three,

    "assumptions": {
        "currency": "USD",
        "billing_tolerance_usd": 5,
        "sla_exposure": "Order value is used as an exposure proxy, not a contractual penalty.",
        "stalled_exposure": "Order value is used as an exposure proxy, not an actual financial loss.",
        "gross_exposure": "May count the same order under multiple exception categories.",
        "sla_date_rule": "Calendar-date comparison against promised delivery date.",
        "cancelled_orders": "Excluded from SLA and stalled shipment detection."
    }
}

with open(
    f"{OUTPUT_DIR}/financial_summary.json",
    "w"
) as f:

    json.dump(result, f, indent=4)


# ==========================================
# 13. PRINT FINAL RESULTS
# ==========================================

print("\nRECONCILIATION COMPLETED")
print("=" * 45)

print("\nEXCEPTION SUMMARY")

for name, values in summary.items():

    print(f"\n{name}")
    print("Records:", values["count"])
    print(
        "Amount at risk: $",
        values["amount_at_risk_usd"]
    )


print("\nTOTAL GROSS EXPOSURE: $", total_exposure)


print("\nCARRIER BREAKDOWN")

for carrier, amount in carrier_summary.items():

    print(carrier, ": $", amount)


print("\nTOP THREE PRIORITY FIXES")

for i, fix in enumerate(top_three, 1):

    print(
        i,
        fix["exception_type"],
        "- $",
        fix["amount_at_risk_usd"],
        "| Records:",
        fix["record_count"]
    )


print("\nGENERATED FILES")
print("1. outputs/exceptions.csv")
print("2. outputs/financial_summary.json")

print("\nReconciliation finished successfully.")

conn.close()
