
import sys
import json
import time
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

start = time.perf_counter()

VIEWS = {

    "vw_dashboard_kpis": """
        SELECT
            COUNT(*) AS total_transactions,
            SUM(f.quantity) AS total_units_sold,
            SUM(f.gross_amount) AS gross_revenue,
            SUM(f.net_amount) AS net_revenue,
            SUM(f.discount_amount) AS total_discount,
            ROUND(AVG(f.net_amount), 2)
                AS avg_transaction_value,
            COUNT(DISTINCT CASE
                WHEN c.customer_key != 0
                THEN c.customer_id
            END) AS unique_customers
        FROM fact_sales f
        JOIN dim_customer c
            ON f.customer_key = c.customer_key
    """,

    "vw_daily_sales": """
        SELECT
            d.full_date AS sales_date,
            COUNT(*) AS transactions,
            SUM(f.quantity) AS units_sold,
            SUM(f.gross_amount) AS gross_revenue,
            SUM(f.net_amount) AS net_revenue
        FROM fact_sales f
        JOIN dim_date d
            ON f.date_key = d.date_key
        GROUP BY d.full_date
    """,

    "vw_monthly_sales": """
        WITH monthly AS (
            SELECT
                TRUNC(d.full_date, 'MM') AS sales_month,
                COUNT(*) AS transactions,
                SUM(f.net_amount) AS revenue
            FROM fact_sales f
            JOIN dim_date d
                ON f.date_key = d.date_key
            GROUP BY TRUNC(d.full_date, 'MM')
        ),
        growth AS (
            SELECT m.*,
                LAG(revenue) OVER (
                    ORDER BY sales_month
                ) AS previous_revenue
            FROM monthly m
        )
        SELECT g.*,
            ROUND(
                (revenue - previous_revenue)
                / NULLIF(previous_revenue, 0) * 100,
                2
            ) AS growth_pct
        FROM growth g
    """,

    "vw_product_performance": """
        SELECT
            p.product_id,
            COUNT(*) AS transactions,
            SUM(f.quantity) AS units_sold,
            SUM(f.net_amount) AS revenue,
            DENSE_RANK() OVER (
                ORDER BY SUM(f.net_amount) DESC
            ) AS revenue_rank
        FROM fact_sales f
        JOIN dim_product p
            ON f.product_key = p.product_key
        GROUP BY p.product_id
    """,

    "vw_store_performance": """
        SELECT
            s.store_id,
            COUNT(*) AS transactions,
            SUM(f.quantity) AS units_sold,
            SUM(f.net_amount) AS revenue,
            DENSE_RANK() OVER (
                ORDER BY SUM(f.net_amount) DESC
            ) AS store_rank
        FROM fact_sales f
        JOIN dim_store s
            ON f.store_key = s.store_key
        GROUP BY s.store_id
    """,

    "vw_channel_performance": """
        SELECT
            c.channel_name,
            COUNT(*) AS transactions,
            SUM(f.net_amount) AS revenue,
            ROUND(
                SUM(f.net_amount) /
                NULLIF(
                    SUM(SUM(f.net_amount)) OVER (), 0
                ) * 100, 2
            ) AS revenue_share_pct
        FROM fact_sales f
        JOIN dim_channel c
            ON f.channel_key = c.channel_key
        GROUP BY c.channel_name
    """,

    "vw_payment_performance": """
        SELECT
            p.payment_method,
            COUNT(*) AS transactions,
            SUM(f.net_amount) AS revenue,
            ROUND(
                COUNT(*) /
                SUM(COUNT(*)) OVER () * 100, 2
            ) AS transaction_share_pct
        FROM fact_sales f
        JOIN dim_payment p
            ON f.payment_key = p.payment_key
        GROUP BY p.payment_method
    """,

    "vw_customer_rfm": """
        WITH metrics AS (
            SELECT
                c.customer_id,
                TRUNC(
                    (SELECT MAX(CAST(transaction_ts AS DATE))
                     FROM fact_sales)
                ) -
                TRUNC(MAX(CAST(f.transaction_ts AS DATE)))
                    AS recency_days,
                COUNT(*) AS frequency,
                SUM(f.net_amount) AS monetary
            FROM fact_sales f
            JOIN dim_customer c
                ON f.customer_key = c.customer_key
            WHERE c.customer_key != 0
            GROUP BY c.customer_id
        ),
        scores AS (
            SELECT m.*,
                NTILE(5) OVER (
                    ORDER BY recency_days DESC, customer_id
                ) AS r_score,
                NTILE(5) OVER (
                    ORDER BY frequency, customer_id
                ) AS f_score,
                NTILE(5) OVER (
                    ORDER BY monetary, customer_id
                ) AS m_score
            FROM metrics m
        )
        SELECT s.*,
            r_score + f_score + m_score AS rfm_score,
            CASE
                WHEN r_score >= 4
                 AND f_score >= 4
                 AND m_score >= 4
                    THEN 'Champions'
                WHEN r_score <= 2 AND f_score >= 3
                    THEN 'At Risk'
                WHEN f_score >= 4
                    THEN 'Loyal Customers'
                WHEN r_score >= 4
                    THEN 'Potential Loyalists'
                ELSE 'Regular Customers'
            END AS customer_segment
        FROM scores s
    """,

    "vw_activity_summary": """
        SELECT
            f.event_type,
            COUNT(*) AS total_events,
            COUNT(DISTINCT CASE
                WHEN c.customer_key != 0
                THEN c.customer_id
            END) AS unique_customers
        FROM fact_customer_activity f
        JOIN dim_customer c
            ON f.customer_key = c.customer_key
        GROUP BY f.event_type
    """,

    "vw_daily_activity": """
        SELECT
            d.full_date AS activity_date,
            a.event_type,
            COUNT(*) AS total_events
        FROM fact_customer_activity a
        JOIN dim_date d
            ON a.date_key = d.date_key
        GROUP BY d.full_date, a.event_type
    """
}

QUERIES = {

    "kpis":
        "SELECT * FROM vw_dashboard_kpis",

    "daily_sales":
        "SELECT * FROM vw_daily_sales ORDER BY sales_date",

    "monthly_sales":
        "SELECT * FROM vw_monthly_sales ORDER BY sales_month",

    "top_products": """
        SELECT * FROM vw_product_performance
        ORDER BY revenue DESC, product_id
        FETCH FIRST 10 ROWS ONLY
    """,

    "store_performance": """
        SELECT * FROM vw_store_performance
        ORDER BY revenue DESC
    """,

    "channel_performance":
        "SELECT * FROM vw_channel_performance",

    "payment_performance":
        "SELECT * FROM vw_payment_performance",

    "customer_segments": """
        SELECT
            customer_segment,
            COUNT(*) AS customers,
            SUM(monetary) AS revenue,
            ROUND(AVG(frequency), 2) AS avg_frequency
        FROM vw_customer_rfm
        GROUP BY customer_segment
        ORDER BY revenue DESC
    """,

    "activity_summary":
        "SELECT * FROM vw_activity_summary",

    "daily_activity": """
        SELECT * FROM vw_daily_activity
        ORDER BY activity_date, event_type
    """
}


def serialize(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, Decimal):
        return float(value)

    raise TypeError(f"Unsupported type: {type(value)}")


print("=" * 60)
print("RETAILX - BUSINESS INTELLIGENCE ENGINE")
print("=" * 60)

with get_connection() as conn:
    with conn.cursor() as cur:

        print("[1/4] Checking Gold warehouse...", flush=True)

        for table in [
            "fact_sales",
            "fact_customer_activity"
        ]:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            count = cur.fetchone()[0]

            if count == 0:
                raise RuntimeError(f"{table} is empty")

            print(f"{table}: {count:,}")

        print("[2/4] Creating analytics views...", flush=True)

        for name, sql in VIEWS.items():

            cur.execute(
                f"CREATE OR REPLACE VIEW {name} AS {sql}"
            )

            print(f"[CREATED] {name}", flush=True)

        print("[3/4] Generating business insights...", flush=True)

        results = {}

        for name, query in QUERIES.items():

            cur.execute(query)

            columns = [
                col[0].lower()
                for col in cur.description
            ]

            results[name] = [
                dict(zip(columns, row))
                for row in cur.fetchall()
            ]

            print(
                f"[SUCCESS] {name}: "
                f"{len(results[name])} rows",
                flush=True
            )

print("[4/4] Exporting analytics report...", flush=True)

report = {
    "project": "RetailX",
    "layer": "GOLD",
    "analytics_modules": len(results),
    "analytics": results,
    "execution_seconds": round(
        time.perf_counter() - start, 2
    )
}

output = REPORTS / "business_analytics.json"

output.write_text(
    json.dumps(report, indent=4, default=serialize),
    encoding="utf-8"
)

print("\nDASHBOARD KPIs")
print(json.dumps(
    results["kpis"],
    indent=4,
    default=serialize
))

print("\nReport saved:", output)
print("[SUCCESS] Business analytics generated")
