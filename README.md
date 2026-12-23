# RetailX — Retail Sales Analytics & Data Warehouse

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/Frontend-React-20232A?logo=react&logoColor=61DAFB">
  <img alt="TypeScript" src="https://img.shields.io/badge/Language-TypeScript-3178C6?logo=typescript&logoColor=white">
  <img alt="Oracle" src="https://img.shields.io/badge/Warehouse-Oracle-F80000?logo=oracle&logoColor=white">
  <img alt="AWS" src="https://img.shields.io/badge/Cloud-AWS-232F3E?logo=amazonaws&logoColor=white">
</p>

An Oracle-powered analytics platform that turns retail sales and customer activity data into reconciled warehouse models, REST APIs, and an interactive business intelligence dashboard.

## Overview

RetailX demonstrates an end-to-end data engineering and full-stack BI workflow. Raw CSV and JSONL sources are ingested into Oracle, validated and transformed through Bronze, Silver, and Gold layers, then exposed through analytical views and a custom React dashboard.

Business teams can use the dashboard to review sales trends, revenue, product and store performance, customer segments, and customer activity. An optional AWS path publishes approved aggregates to private S3 for a read-only Lambda API; cloud deployment is prepared but not live.

## Features

- **Business intelligence:** KPI overview, daily/monthly sales, product and store rankings, channel and payment mix, RFM segments, and customer activity.
- **Data warehouse:** Oracle dimensional model with sales and customer activity fact tables.
- **ETL and quality:** Batch/file tracking, duplicate-load protection, validation, rejection logging, and reconciliation.
- **Full-stack application:** FastAPI backend and responsive React, TypeScript, and Vite dashboard.
- **Interactive reporting:** Search, sorting, date-range controls, refresh, CSV export, light/dark/system themes, and mobile navigation.
- **Cloud-ready analytics:** Explicit aggregate allowlist, snapshot validation, and prepared private-S3/Lambda/API Gateway deployment.

## Architecture and data workflow

```mermaid
flowchart LR
    Files[CSV and JSONL sources] --> Bronze[Bronze: raw payloads and batch tracking]
    Bronze --> Silver[Silver: validation and cleansing]
    Silver --> Gold[Gold: Oracle dimensional warehouse]
    Gold --> Views[Analytical views]
    Views --> API[FastAPI read-only endpoints]
    API --> UI[React analytics dashboard]

    Gold --> Export[Parquet export]
    Export --> Lake[S3 data lake]
    Lake --> Athena[Athena catalog and reports]

    Gold --> Publish[Reconciled aggregate publisher]
    Publish --> Snapshot[Private S3 dashboard snapshot]
    Snapshot --> Lambda[Prepared Lambda reader]
    Lambda --> Gateway[Prepared API Gateway HTTP API]
    Gateway --> UI
```

1. **Bronze:** `pipeline/bronze_ingestion.py` loads CSV/JSONL records as raw payloads and records file hashes, batch status, and rejects.
2. **Silver:** SQL procedures and pipeline scripts validate and clean customer, product, store, supplier, sales, and activity data; processing records distinguish accepted and rejected rows.
3. **Gold:** `scripts/create_gold.py` creates dimensions and facts; `pipeline/analytics.py` creates reporting views used by the local API.
4. **Analytics:** FastAPI serves read-only warehouse queries. The frontend validates API response fields and renders dashboard modules.
5. **Optional cloud path:** Existing export tooling writes Parquet for S3/Athena. The separate dashboard publisher reconciles approved aggregates before publishing snapshots for the prepared serverless reader. This path is not a live demo.

## Oracle warehouse

The Gold layer uses a dimensional model:

- **Dimensions:** `dim_date`, `dim_customer`, `dim_product`, `dim_store`, `dim_supplier`, `dim_channel`, and `dim_payment`.
- **Facts:** `fact_sales` records transaction measures and dimension keys; `fact_customer_activity` stores customer events and event context.
- **Integrity:** primary/foreign keys, unique transaction and event IDs, quantity/discount checks, and query-supporting indexes.
- **Customer history:** customer dimension rows include effective dates and current-record tracking.
- **Analytics:** views calculate dashboard KPIs, daily/monthly revenue and growth, product/store rankings, channel/payment distribution, RFM segments, and activity summaries.

## Dashboard

The custom dashboard includes Overview, Sales Analytics, Product Intelligence, Customer Intelligence, Store Performance, Channels & Payments, Data Pipeline, Cloud Analytics, and Settings sections. It supports responsive desktop and mobile layouts.

<table>
  <tr>
    <th>Landing page — desktop</th>
    <th>Dashboard — desktop</th>
  </tr>
  <tr>
    <td><img src="docs/retailx/landing1440.png" alt="RetailX landing page on desktop"></td>
    <td><img src="docs/retailx/dashboard1440.png" alt="RetailX analytics dashboard on desktop"></td>
  </tr>

## Technology

| Area | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, TanStack Query, Recharts |
| Backend | Python, FastAPI, Uvicorn, `python-oracledb` |
| Warehouse and SQL | Oracle Database, PL/SQL, dimensional modeling |
| Data engineering | CSV/JSONL ingestion, Pandas, PySpark, PyArrow, Parquet |
| Cloud analytics | AWS S3, Athena, Lambda, API Gateway, CloudWatch |
| Infrastructure | AWS CloudFormation |

## Repository structure

```text
backend/       FastAPI Oracle API
cloud/         Lambda reader and aggregate contract
config/        Oracle connection configuration
data/          Source, curated, and cloud-export datasets
docs/          Architecture, deployment notes, and screenshots
frontend/      React dashboard and frontend tests
infra/         CloudFormation template and IAM policy
pipeline/      Bronze/Silver/Gold, analytics, export, and publication
scripts/       Oracle schema setup and deployment utilities
sql/           Bronze/Silver DDL and cleansing procedures
tests/         API, cloud, and live QA tests
```

## Local setup

Prerequisites: Python 3.11+, Node.js 22.12+, and an Oracle Database reachable from the development machine. From the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the Oracle connection values in `.env` (never commit this file):

```dotenv
ORACLE_USER=
ORACLE_PASSWORD=
ORACLE_DSN=localhost:1521/FREEPDB1
RETAILX_S3_BUCKET=
AWS_REGION=ap-south-1
```

The S3 bucket and AWS region are needed only for cloud publisher workflows. To initialize a local Oracle schema, `python scripts/setup_oracle.py` interactively creates or configures the `RETAILX` user; then create the Bronze, Silver, and Gold schemas using the corresponding scripts in `scripts/`. Keep database credentials out of source control and frontend variables.

Start the API from the repository root:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm ci
npm run dev -- --host localhost --port 5173 --strictPort
```

Open the landing page at `http://localhost:5173/`, dashboard at `http://localhost:5173/dashboard`, and interactive FastAPI documentation at `http://127.0.0.1:8000/docs`.

## API

All backend routes are read-only `GET` endpoints. Interactive OpenAPI/Swagger documentation is available at `/docs` while the local API is running.

| Endpoint | Description |
|---|---|
| `/` | API service information |
| `/api/health` | API and Oracle connection health |
| `/api/dashboard/kpis` | Executive KPI summary |
| `/api/sales/daily` | Daily sales and revenue |
| `/api/sales/monthly` | Monthly revenue and growth |
| `/api/products/top?limit=10` | Top products; `limit` is 1–100 |
| `/api/stores/performance` | Store sales rankings |
| `/api/channels/performance` | Channel revenue and share |
| `/api/payments/performance` | Payment transactions and share |
| `/api/customers/segments` | RFM customer segment summary |
| `/api/activity/summary` | Customer activity by event type |
| `/api/activity/daily` | Customer activity by day and event |
| `/api/warehouse/status` | Sales and customer activity fact counts |

## Tests and checks

From the repository root:

```powershell
python -m pytest tests/test_api.py tests/test_cloud.py -q
python scripts/build_lambda.py
```

Frontend checks:

```powershell
Set-Location frontend
npm run lint
npm run build
node --test tests/reconciliation.test.mjs
```

Tests that query Oracle require a reachable database with the RetailX schemas and views initialized.

## Future enhancements

- Add authenticated access before exposing analytics to a wider audience.
- Automate scheduled, monitored ETL and aggregate publication.
- Deploy the frontend to an approved static hosting service.
- Explore forecasting and additional retail performance analyses.

---

**Focus areas:** Business Intelligence · Data Warehousing · SQL · ETL · Full-Stack Development
