
import sys
import logging
from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("retailx")

app = FastAPI(
    title="RetailX Intelligence API",
    description="Retail Data Warehouse and Business Intelligence API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"]
)


def fetch_data(sql, params=None):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params or {})

                columns = [
                    col[0].lower()
                    for col in cur.description
                ]

                return [
                    dict(zip(columns, row))
                    for row in cur.fetchall()
                ]

    except Exception:
        logger.exception("Database query failed")

        raise HTTPException(
            status_code=503,
            detail="Warehouse query failed"
        )


@app.get("/")
def root():
    return {
        "project": "RetailX Intelligence",
        "version": "1.0.0",
        "status": "running",
        "documentation": "/docs"
    }


@app.get("/api/health")
def health():
    fetch_data("SELECT 1 AS connected FROM dual")

    return {
        "status": "healthy",
        "database": "Oracle",
        "database_connected": True,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat()
    }


@app.get("/api/dashboard/kpis")
def dashboard_kpis():
    return fetch_data(
        "SELECT * FROM vw_dashboard_kpis"
    )[0]


@app.get("/api/sales/daily")
def daily_sales():
    return fetch_data("""
        SELECT * FROM vw_daily_sales
        ORDER BY sales_date
    """)


@app.get("/api/sales/monthly")
def monthly_sales():
    return fetch_data("""
        SELECT * FROM vw_monthly_sales
        ORDER BY sales_month
    """)


@app.get("/api/products/top")
def top_products(
    limit: int = Query(10, ge=1, le=100)
):
    return fetch_data("""
        SELECT * FROM (
            SELECT v.*,
                ROW_NUMBER() OVER (
                    ORDER BY revenue DESC, product_id
                ) AS row_num
            FROM vw_product_performance v
        )
        WHERE row_num <= :limit
        ORDER BY row_num
    """, {"limit": limit})


@app.get("/api/stores/performance")
def store_performance():
    return fetch_data("""
        SELECT * FROM vw_store_performance
        ORDER BY revenue DESC
    """)


@app.get("/api/channels/performance")
def channel_performance():
    return fetch_data("""
        SELECT * FROM vw_channel_performance
        ORDER BY revenue DESC
    """)


@app.get("/api/payments/performance")
def payment_performance():
    return fetch_data("""
        SELECT * FROM vw_payment_performance
        ORDER BY transactions DESC
    """)


@app.get("/api/customers/segments")
def customer_segments():
    return fetch_data("""
        SELECT
            customer_segment,
            COUNT(*) AS customers,
            SUM(monetary) AS revenue,
            ROUND(AVG(frequency), 2) AS avg_frequency
        FROM vw_customer_rfm
        GROUP BY customer_segment
        ORDER BY revenue DESC
    """)


@app.get("/api/activity/summary")
def activity_summary():
    return fetch_data("""
        SELECT * FROM vw_activity_summary
        ORDER BY total_events DESC
    """)


@app.get("/api/activity/daily")
def daily_activity():
    return fetch_data("""
        SELECT * FROM vw_daily_activity
        ORDER BY activity_date, event_type
    """)


@app.get("/api/warehouse/status")
def warehouse_status():
    return fetch_data("""
        SELECT 'Sales' AS dataset,
            COUNT(*) AS records
        FROM fact_sales

        UNION ALL

        SELECT 'Customer Activity',
            COUNT(*)
        FROM fact_customer_activity
    """)
