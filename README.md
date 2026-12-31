# SwiftShip Logistics – Data Reconciliation & Exception Dashboard

## Project Overview
SwiftShip is a logistics data reconciliation solution developed to identify shipment delays, billing discrepancies, stalled shipments, and data conflicts.

## Key Features
- Ingests ERP orders, invoice records, and tracking events.
- Uses SQLite for structured data storage.
- Detects SLA breaches, billing overcharges, stalled shipments, and orphan records.
- Calculates financial exposure across exception categories and carriers.
- Provides an interactive Streamlit dashboard.
- Includes evidence exploration and quarantined record tracking.

## Tech Stack
- Python
- Pandas
- SQLite
- Streamlit
- Plotly

## Project Structure
- `data/` – Input datasets
- `src/` – Python source code
- `outputs/` – Reconciliation results and customer handover
- `requirements.txt` – Project dependencies

## Run Locally

1. Clone the repository:
   `git clone https://github.com/nilamwarbhoomika-spec/SwiftShip.git`

2. Install dependencies:
   `pip install -r requirements.txt`

3. Run the dashboard:
   `streamlit run src/dashboard.py`

## Live Dashboard
https://swiftship-c3j1umeganrgci9s6xdbo.streamlit.app/

## Author
Bhoomika Nilamwar
