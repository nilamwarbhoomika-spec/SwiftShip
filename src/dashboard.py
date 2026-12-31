import json
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# =========================================================
# 1. PAGE CONFIGURATION AND PATHS
# =========================================================

st.set_page_config(
    page_title="SwiftShip Analytics",
    page_icon="🚚",
    layout="wide"
)

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "outputs"
DB_PATH = OUTPUT_DIR / "swiftship.db"


# =========================================================
# 2. LOAD EXISTING OUTPUTS AND SOURCE DATABASE
# =========================================================

@st.cache_data
def load_data():
    exceptions_path = OUTPUT_DIR / "exceptions.csv"
    summary_path = OUTPUT_DIR / "financial_summary.json"

    if not exceptions_path.exists():
        raise FileNotFoundError(f"Missing file: {exceptions_path}")

    if not summary_path.exists():
        raise FileNotFoundError(f"Missing file: {summary_path}")

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Missing database: {DB_PATH}. "
            "Make sure outputs/swiftship.db is included in the project."
        )

    exceptions = pd.read_csv(exceptions_path)

    with open(summary_path, "r", encoding="utf-8") as file:
        summary = json.load(file)

    # Read original source records for the evidence panel.
    with sqlite3.connect(DB_PATH) as conn:
        orders = pd.read_sql_query("SELECT * FROM orders", conn)
        tracking = pd.read_sql_query("SELECT * FROM tracking_events", conn)
        invoices = pd.read_sql_query("SELECT * FROM invoices", conn)
        quarantine = pd.read_sql_query("SELECT * FROM quarantine", conn)

    return exceptions, summary, orders, tracking, invoices, quarantine


try:
    df, summary, orders, tracking, invoices, quarantine = load_data()
except Exception as error:
    st.error(f"Unable to load dashboard data: {error}")
    st.stop()


# =========================================================
# 3. PREPARE DATA
# =========================================================

required_columns = {
    "order_id",
    "exception_type",
    "carrier",
    "customer_tier",
    "amount_at_risk_usd",
    "description",
    "details"
}

missing_columns = required_columns - set(df.columns)

if missing_columns:
    st.error(
        "The exceptions.csv file is missing these columns: "
        + ", ".join(sorted(missing_columns))
    )
    st.stop()

df["amount_at_risk_usd"] = pd.to_numeric(
    df["amount_at_risk_usd"], errors="coerce"
).fillna(0)

for frame in (orders, tracking, invoices):
    if "order_id" in frame.columns:
        frame["order_id"] = frame["order_id"].astype(str)

orders["carrier"] = (
    orders["carrier"].fillna("").astype(str).str.strip()
)
orders["carrier_filter"] = orders["carrier"].replace("", "Unknown")

orders["promised_delivery"] = pd.to_datetime(
    orders["promised_delivery"], errors="coerce"
)

tracking["event_time"] = pd.to_datetime(
    tracking["event_time"], errors="coerce"
)

invoices["amount"] = pd.to_numeric(
    invoices["amount"], errors="coerce"
)

# Fixed analysis date used by the reconciliation pipeline.
AS_OF = pd.Timestamp("2026-12-31 12:00:00")


# =========================================================
# 4. PAGE HEADER
# =========================================================

st.title("🚚 SwiftShip Analytics Dashboard")

st.markdown(
    "### Logistics Intelligence & Financial Reconciliation"
)

st.caption(
    "Monitor shipment exceptions, billing discrepancies, "
    "carrier performance and data quality."
)

st.divider()


# =========================================================
# 5. SIDEBAR FILTERS
# =========================================================

st.sidebar.title("Dashboard Filters")

exception_options = sorted(
    df["exception_type"].dropna().unique().tolist()
)

carrier_options = sorted(
    df["carrier"].fillna("Unknown").unique().tolist()
)

tier_options = sorted(
    df["customer_tier"].fillna("Unknown").unique().tolist()
)

selected_exceptions = st.sidebar.multiselect(
    "Exception Type",
    exception_options,
    default=exception_options
)

selected_carriers = st.sidebar.multiselect(
    "Carrier",
    carrier_options,
    default=carrier_options
)

selected_tiers = st.sidebar.multiselect(
    "Customer Tier",
    tier_options,
    default=tier_options
)

filtered_df = df[
    df["exception_type"].isin(selected_exceptions)
    & df["carrier"].fillna("Unknown").isin(selected_carriers)
    & df["customer_tier"].fillna("Unknown").isin(selected_tiers)
].copy()

# The SLA denominator must not depend on the exception-type filter.
# Otherwise selecting only "Billing Overcharge" would distort the SLA rate.
eligible_orders = orders[
    (orders["order_status"].fillna("").str.lower() != "cancelled")
    & orders["carrier_filter"].isin(selected_carriers)
    & orders["customer_tier"].fillna("Unknown").isin(selected_tiers)
].copy()

sla_order_ids = set(
    df.loc[
        (df["exception_type"] == "SLA Breach")
        & df["carrier"].fillna("Unknown").isin(selected_carriers)
        & df["customer_tier"].fillna("Unknown").isin(selected_tiers),
        "order_id"
    ].astype(str)
)

sla_breached_orders = len(
    sla_order_ids.intersection(set(eligible_orders["order_id"]))
)

sla_denominator = eligible_orders["order_id"].nunique()

sla_rate = (
    sla_breached_orders / sla_denominator * 100
    if sla_denominator > 0 else 0
)

total_exposure = filtered_df["amount_at_risk_usd"].sum()

billing_df = filtered_df[
    filtered_df["exception_type"] == "Billing Overcharge"
]

billing_amount = billing_df["amount_at_risk_usd"].sum()
billing_records = len(billing_df)
quarantine_count = len(quarantine)


# =========================================================
# 6. REQUIRED KEY PERFORMANCE INDICATORS
# =========================================================

st.subheader("Key Performance Indicators")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Money at Risk",
    f"${total_exposure:,.2f}"
)

col2.metric(
    "SLA Breach Rate",
    f"{sla_rate:.1f}%"
)

col3.metric(
    "Billing Exceptions Found",
    f"${billing_amount:,.2f}",
    help=(
        f"{billing_records} billing exception records. "
        "This includes invoices flagged for cancelled shipments, "
        "where the invoice amount is counted by the current reconciliation logic."
    )
)

col4.metric(
    "Quarantined Records",
    quarantine_count
)

st.caption(
    f"SLA breach rate = {sla_breached_orders} distinct breached orders "
    f"÷ {sla_denominator} non-cancelled ERP orders matching the selected "
    "carrier and customer-tier filters. The exception-type filter does "
    "not change this denominator."
)

st.caption(
    "Money at risk is the sum of the currently filtered exception records. "
    "SLA and stalled-shipment amounts use order value as an exposure proxy, "
    "not a confirmed penalty or realized loss. An order may appear in more "
    "than one exception category."
)

st.divider()


# =========================================================
# 7. EXCEPTION SUMMARY CHARTS
# =========================================================

st.subheader("Exception Analysis")

if filtered_df.empty:
    st.warning("No records match the selected filters.")
else:
    exception_summary = (
        filtered_df.groupby("exception_type")
        .agg(
            Records=("order_id", "size"),
            Exposure=("amount_at_risk_usd", "sum")
        )
        .reset_index()
    )

    chart1, chart2 = st.columns(2)

    with chart1:
        st.markdown("**Exception Distribution**")

        fig1 = px.pie(
            exception_summary,
            names="exception_type",
            values="Records",
            hole=0.45
        )

        fig1.update_layout(
            height=350,
            margin=dict(t=20, b=20)
        )

        st.plotly_chart(
            fig1,
            use_container_width=True
        )

    with chart2:
        st.markdown("**Financial Exposure by Exception**")

        fig2 = px.bar(
            exception_summary,
            x="exception_type",
            y="Exposure",
            text_auto=".2s",
            color="exception_type"
        )

        fig2.update_layout(
            height=350,
            xaxis_title="Exception Type",
            yaxis_title="Exposure (USD)",
            showlegend=False,
            margin=dict(t=20, b=20)
        )

        st.plotly_chart(
            fig2,
            use_container_width=True
        )

st.divider()


# =========================================================
# 8. CARRIER PERFORMANCE
# =========================================================

st.subheader("Carrier-wise Financial Exposure")

if not filtered_df.empty:
    carrier_summary = (
        filtered_df.groupby("carrier")["amount_at_risk_usd"]
        .sum()
        .reset_index()
        .sort_values("amount_at_risk_usd", ascending=False)
    )

    fig3 = px.bar(
        carrier_summary,
        x="carrier",
        y="amount_at_risk_usd",
        color="carrier",
        text_auto=".2s"
    )

    fig3.update_layout(
        height=380,
        xaxis_title="Carrier",
        yaxis_title="Exposure (USD)",
        showlegend=False
    )

    st.plotly_chart(
        fig3,
        use_container_width=True
    )
else:
    st.info("No carrier data available for these filters.")

st.divider()


# =========================================================
# 9. TOP THREE PRIORITY FIXES
# =========================================================

st.subheader("Top Three Priority Fixes")

st.caption(
    "Ranking is recalculated using the currently filtered exception records."
)

if not filtered_df.empty:
    priority_summary = (
        filtered_df.groupby("exception_type")
        .agg(
            amount_at_risk_usd=("amount_at_risk_usd", "sum"),
            record_count=("order_id", "size")
        )
        .sort_values("amount_at_risk_usd", ascending=False)
        .head(3)
    )

    for index, (name, values) in enumerate(
        priority_summary.iterrows(), start=1
    ):
        col1, col2, col3 = st.columns([1, 4, 2])

        col1.markdown(f"### #{index}")
        col2.markdown(f"**{name}**")
        col2.caption(f"{int(values['record_count'])} exception records")

        col3.metric(
            "Exposure",
            f"${values['amount_at_risk_usd']:,.2f}"
        )
else:
    st.info("No priority fixes to display for these filters.")

st.divider()


# =========================================================
# 10. DETAILED EXCEPTION RECORDS
# =========================================================

st.subheader("Detailed Exception Records")

st.caption(
    "Select an exception below to inspect its original ERP, tracking "
    "and invoice records."
)

if not filtered_df.empty:
    display_df = filtered_df.drop(
        columns=["details"],
        errors="ignore"
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True
    )

    csv_data = filtered_df.to_csv(index=False).encode("utf-8")

    st.download_button(
        label="Download Filtered Exceptions CSV",
        data=csv_data,
        file_name="swiftship_filtered_exceptions.csv",
        mime="text/csv"
    )

    st.markdown("### Exception Evidence Explorer")

    selectable_indices = filtered_df.index.tolist()

    def exception_label(row_index):
        row = filtered_df.loc[row_index]
        return (
            f"{row['order_id']} | {row['exception_type']} | "
            f"{row['carrier']} | ${row['amount_at_risk_usd']:,.2f}"
        )

    selected_index = st.selectbox(
        "Choose an exception record",
        options=selectable_indices,
        format_func=exception_label
    )

    selected_exception = filtered_df.loc[selected_index]
    selected_order_id = str(selected_exception["order_id"])

    st.markdown(
        f"**Selected:** {selected_order_id} — "
        f"{selected_exception['exception_type']}"
    )
    st.write(selected_exception["description"])

    try:
        exception_details = json.loads(selected_exception["details"])
    except (TypeError, ValueError):
        exception_details = {}

    with st.expander("Reconciliation evidence/details", expanded=False):
        st.json(exception_details)

    # Find original records from the SQLite database.
    erp_record = orders[
        orders["order_id"] == selected_order_id
    ]

    tracking_records = tracking[
        tracking["order_id"] == selected_order_id
    ].sort_values("event_time")

    invoice_records = invoices[
        invoices["order_id"] == selected_order_id
    ].sort_values("invoice_date")

    erp_col, tracking_col, invoice_col = st.columns(3)

    with erp_col:
        st.markdown("#### ERP Order")
        if erp_record.empty:
            st.info("No matching ERP order. This may be an orphan record.")
        else:
            st.dataframe(
                erp_record,
                use_container_width=True,
                hide_index=True
            )

    with tracking_col:
        st.markdown("#### Carrier Tracking")
        if tracking_records.empty:
            st.info("No tracking events found for this order.")
        else:
            st.dataframe(
                tracking_records,
                use_container_width=True,
                hide_index=True
            )

    with invoice_col:
        st.markdown("#### Invoice Ledger")
        if invoice_records.empty:
            st.info("No invoice found for this order.")
        else:
            st.dataframe(
                invoice_records,
                use_container_width=True,
                hide_index=True
            )

else:
    st.info("No exception records to display.")

st.divider()


# =========================================================
# 11. QUARANTINE RECORDS
# =========================================================

st.subheader("Quarantined Records")

st.caption(
    "These records were excluded or held during ingestion because "
    "they did not pass data-quality checks."
)

if quarantine.empty:
    st.success("There are currently no quarantined records.")
else:
    st.dataframe(
        quarantine[
            ["source", "record_id", "reason", "created_at"]
        ],
        use_container_width=True,
        hide_index=True
    )

    with st.expander("View raw quarantined records"):
        st.dataframe(
            quarantine,
            use_container_width=True,
            hide_index=True
        )

st.divider()


# =========================================================
# 12. FINANCIAL SUMMARY
# =========================================================

st.subheader("Financial Summary")

st.json({
    "Analysis Date": summary.get("analysis_date"),
    "Original Gross Exposure USD":
        summary.get("total_gross_exposure_usd"),
    "Exception Summary":
        summary.get("exception_summary"),
    "Carrier Summary":
        summary.get("carrier_summary"),
    "Assumptions":
        summary.get("assumptions")
})


# =========================================================
# 13. FOOTER
# =========================================================

st.divider()

st.caption(
    "SwiftShip Analytics | Logistics Intelligence "
    "& Financial Reconciliation"
)

st.caption(
    "Built using Python, Pandas, SQLite, Streamlit and Plotly."
)
