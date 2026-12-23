
# RetailX — Retail Intelligence & Analytics Platform

RetailX is an end-to-end retail analytics platform that transforms raw sales data into actionable business insights through a structured data warehouse and an interactive executive dashboard.

## Overview

RetailX bridges the gap between raw retail data and intelligent business decision-making by combining data engineering, business intelligence, and modern web technologies.

## Key Features

- Interactive executive dashboard
- Real-time queries against the Oracle Data Warehouse
- Sales and revenue analytics
- Business performance and KPI monitoring
- Data cleaning and transformation
- ETL-based data processing
- RESTful API integration
- Responsive desktop and mobile interface

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | Oracle Database |
| Data Processing | Python, SQL, ETL |
| Analytics | Custom Business Intelligence Dashboard |
| Version Control | Git & GitHub |

## System Architecture

```mermaid
flowchart TD
    A[Raw Retail CSV Data] --> B[ETL Pipeline]
    B --> C[Data Cleaning and Transformation]
    C --> D[Oracle Data Warehouse]
    D --> E[FastAPI Backend]
    E --> F[React Frontend]
    F --> G[Executive Analytics Dashboard]
```

## Data Warehouse

RetailX uses a structured data warehouse to support analytical queries, sales reporting, and business performance monitoring.

The ETL pipeline extracts raw retail data, cleans and transforms it, and loads it into the Oracle database for analytical processing.

## Screenshots

### Landing Page

![Landing Page](docs/retailx/landing1440.png)

### Executive Dashboard

![Dashboard](docs/retailx/dashboard1440.png)

### Mobile Experience

![Mobile Dashboard](docs/retailx/dashboard390.png)

## Local Development

Start the frontend:

```bash
npm install
npm run dev
```

Configure the Oracle database connection and start the FastAPI backend using the project's backend configuration.

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Dashboard | http://localhost:5173/dashboard |
| API Documentation | http://127.0.0.1:8000/docs |

## Project Objectives

- Transform raw sales data into meaningful insights.
- Implement a structured retail data warehouse.
- Simplify business performance analysis.
- Demonstrate practical data engineering and full-stack development.
- Enable data-driven business decision-making.

## Future Enhancements

- AI-powered sales forecasting
- Automated ETL scheduling
- Advanced customer segmentation
- Role-based access control
- Cloud deployment

---

**RetailX — From Raw Data to Intelligent Decisions.**
