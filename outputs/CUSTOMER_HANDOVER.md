# SwiftShip Logistics — Customer Handover
**Prepared for:** VP Operations  
**Project:** Forward Deployed Engineering — Exception Monitoring & Reconciliation  
**Reporting date:** 31 December 2026

## 1. Executive Summary

The SwiftShip exception-monitoring pipeline consolidates ERP orders, carrier tracking events and invoice records to identify operational and billing issues.

The current dataset contains **60 orders, 231 tracking events and 61 invoices**. Two records were quarantined because carrier codes were missing.

The reconciliation identified **$173,115 in gross exposure** across four exception categories. This is an investigation-priority figure, not confirmed financial loss or recoverable savings. Categories may overlap, and SLA breach and stalled-shipment exposure use order value as a proxy rather than contractual penalties.

## 2. Biggest Issues Identified

| Exception category | Records | Gross exposure |
|---|---:|---:|
| SLA Breach | 26 | $139,907 |
| Stalled Shipment | 6 | $30,048 |
| Billing Overcharge | 36 | $2,710 |
| Orphan / Conflict | 6 | $450 |
| **Total** | **74** | **$173,115** |

**Priority actions:**
1. Investigate SLA breaches with carriers and validate applicable service-level penalties.
2. Follow up on stalled shipments and obtain updated delivery scans.
3. Review invoice overcharges against contracted rates and raise disputes where confirmed.

The carrier-level exposure currently reported is: DHL $56,626, FedEx $56,319, BlueDart $32,467, Delhivery $20,578 and Unknown $7,125. These amounts are gross exception exposure, not confirmed carrier liability.

## 3. Monthly Savings Opportunity

The business scenario indicates estimated losses of approximately **$18,000 per month**. This is a planning estimate, not a saving demonstrated by the generated dataset.

The dashboard's $173,115 gross exposure must not be presented as monthly savings. Finance and Operations should validate the actual recurring loss baseline, remove overlapping exceptions and confirm recoverable amounts before setting a savings target.

## 4. Day 1 and 30-Day Action Plan

**Day 1**
- Review the highest-value SLA and stalled-shipment exceptions.
- Assign owners to each open exception.
- Validate billing discrepancies against carrier contracts.
- Contact carriers for missing scans and unresolved delivery updates.
- Review quarantined records and correct missing carrier information at source.

**Within 30 days**
- Establish a daily exception review with Operations and Finance.
- Track carrier-wise SLA performance and recurring delay patterns.
- Submit validated invoice disputes and monitor resolution.
- Review data-quality failures with the teams responsible for ERP and carrier feeds.
- Report weekly progress against the KPIs listed below.

## 5. Current System Capabilities

The current solution provides:
- Ingestion of ERP orders, tracking events and invoice records into SQLite.
- Duplicate handling and quarantine of records that cannot be processed.
- Reconciliation for SLA breaches, billing overcharges, stalled shipments and orphan/conflict records.
- Carrier and customer-tier filtering in the Streamlit dashboard.
- KPI cards, exception summaries and carrier-level exposure charts.
- An evidence explorer showing ERP, tracking and invoice records for a selected order.
- A quarantine view for investigating rejected records.

The current dataset is a demonstration dataset. Production use requires validation against live source systems, contractual rules and operational ownership.

## 6. Weeks 2–4: IT and ERP Requirements

- Confirm access to ERP order data, contracted rates, promised delivery dates and order status.
- Agree on carrier tracking-feed formats, authentication and update frequency.
- Define stable order IDs and event IDs across systems.
- Confirm currency, timezone and date-format standards.
- Establish secure database hosting, access controls, backups and monitoring.
- Agree on retry rules, duplicate-event handling and quarantine ownership.
- Confirm how approved billing disputes and SLA claims will be recorded in the relevant business systems.

## 7. Operational Runbooks

### A. Carrier Feed Outage
1. Confirm the feed outage and identify the affected carrier.
2. Record the last successful update and affected shipments.
3. Notify the Operations and IT owners.
4. Request a carrier status file or manual shipment updates where available.
5. Restore the feed and process missed events.
6. Check for duplicates and confirm that shipment statuses are current.
7. Record the incident, duration and affected orders.

### B. Quarantine Backlog
1. Review the quarantine table and group records by rejection reason.
2. Identify whether the issue is missing data, invalid formatting or an unmatched order.
3. Assign each issue to its responsible data owner.
4. Correct the source record where possible.
5. Reprocess corrected records through the normal ingestion process.
6. Verify that records are linked correctly and no duplicates were introduced.
7. Track unresolved records and escalate ageing items.

## 8. 30-Day Success KPIs

- **SLA performance:** Percentage of non-cancelled orders delivered within the promised date.
- **Stalled shipments:** Number of shipments with no tracking update for more than 48 hours.
- **Billing accuracy:** Number and value of confirmed invoice discrepancies.
- **Data quality:** Number of quarantined and orphan records, and time to resolution.
- **Carrier performance:** SLA breach rate by carrier.
- **Resolution efficiency:** Average time from exception detection to closure.

**Handover conclusion:** The current solution provides a working foundation for shipment exception visibility and invoice reconciliation. The next priority is to validate the findings against production data, assign operational owners and establish reliable ERP and carrier-feed integrations.
