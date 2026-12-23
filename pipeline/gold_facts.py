
import sys
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

start = time.perf_counter()

print("=" * 60)
print("RETAILX - GOLD FACT TABLE LOADING")
print("=" * 60)

# Verify previous phase reports

for filename, key in [
    ("silver_sales_report.json", "reconciled"),
    ("silver_activity_report.json", "reconciled"),
    ("gold_dimensions_report.json", "scd_type_2_valid")
]:
    path = REPORTS / filename

    if not path.exists():
        raise RuntimeError(f"Missing report: {filename}")

    report = json.loads(path.read_text(encoding="utf-8"))

    if report.get(key) is not True:
        raise RuntimeError(f"Validation failed: {filename}")


with get_connection() as conn:
    with conn.cursor() as cur:

        try:

            print("[1/6] Checking source records...", flush=True)

            cur.execute("SELECT COUNT(*) FROM silver_sales")
            source_sales = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*)
                FROM silver_customer_activity
            """)
            source_activity = cur.fetchone()[0]

            if source_sales == 0 or source_activity == 0:
                raise RuntimeError("Silver source table is empty")

            print(f"Silver sales: {source_sales:,}")
            print(f"Silver activity: {source_activity:,}")

            print("[2/6] Loading FACT_SALES...", flush=True)

            cur.execute("""
                MERGE INTO fact_sales t

                USING (
                    SELECT
                        s.transaction_id,
                        s.transaction_ts,
                        d.date_key,

                        CASE
                            WHEN s.customer_id IS NULL THEN 0
                            ELSE c.customer_key
                        END AS customer_key,

                        p.product_key,
                        st.store_key,
                        ch.channel_key,
                        pm.payment_key,

                        s.quantity,
                        s.unit_price,
                        s.discount_pct,
                        s.gross_amount,

                        ROUND(
                            s.gross_amount - s.net_amount, 2
                        ) AS discount_amount,

                        s.net_amount

                    FROM silver_sales s

                    JOIN dim_date d
                        ON d.full_date =
                        TRUNC(CAST(s.transaction_ts AS DATE))

                    LEFT JOIN dim_customer c
                        ON c.customer_id = s.customer_id
                        AND s.transaction_ts >= c.effective_from
                        AND (
                            c.effective_to IS NULL
                            OR s.transaction_ts < c.effective_to
                        )

                    JOIN dim_product p
                        ON p.product_id = s.product_id

                    JOIN dim_store st
                        ON st.store_id = s.store_id

                    JOIN dim_channel ch
                        ON ch.channel_name = s.channel

                    JOIN dim_payment pm
                        ON pm.payment_method = s.payment_method

                ) s

                ON (t.transaction_id = s.transaction_id)

                WHEN NOT MATCHED THEN INSERT (
                    transaction_id,
                    transaction_ts,
                    date_key,
                    customer_key,
                    product_key,
                    store_key,
                    channel_key,
                    payment_key,
                    quantity,
                    unit_price,
                    discount_pct,
                    gross_amount,
                    discount_amount,
                    net_amount
                )

                VALUES (
                    s.transaction_id,
                    s.transaction_ts,
                    s.date_key,
                    s.customer_key,
                    s.product_key,
                    s.store_key,
                    s.channel_key,
                    s.payment_key,
                    s.quantity,
                    s.unit_price,
                    s.discount_pct,
                    s.gross_amount,
                    s.discount_amount,
                    s.net_amount
                )
            """)

            inserted_sales = cur.rowcount

            print(
                f"New sales inserted: {inserted_sales:,}",
                flush=True
            )

            print("[3/6] Loading FACT_CUSTOMER_ACTIVITY...", flush=True)

            cur.execute("""
                MERGE INTO fact_customer_activity t

                USING (
                    SELECT
                        s.event_id,

                        CASE
                            WHEN s.customer_id IS NULL THEN 0
                            ELSE c.customer_key
                        END AS customer_key,

                        d.date_key,
                        s.event_timestamp,
                        s.event_type,
                        s.device_os,
                        s.device_type,
                        s.context_campaign,
                        s.context_source

                    FROM silver_customer_activity s

                    JOIN dim_date d
                        ON d.full_date =
                        TRUNC(CAST(s.event_timestamp AS DATE))

                    LEFT JOIN dim_customer c
                        ON c.customer_id = s.customer_id
                        AND s.event_timestamp >= c.effective_from
                        AND (
                            c.effective_to IS NULL
                            OR s.event_timestamp < c.effective_to
                        )

                ) s

                ON (t.event_id = s.event_id)

                WHEN NOT MATCHED THEN INSERT (
                    event_id,
                    customer_key,
                    date_key,
                    event_timestamp,
                    event_type,
                    device_os,
                    device_type,
                    context_campaign,
                    context_source,
                    event_count
                )

                VALUES (
                    s.event_id,
                    s.customer_key,
                    s.date_key,
                    s.event_timestamp,
                    s.event_type,
                    s.device_os,
                    s.device_type,
                    s.context_campaign,
                    s.context_source,
                    1
                )
            """)

            inserted_activity = cur.rowcount

            print(
                f"New events inserted: {inserted_activity:,}",
                flush=True
            )

            print("[4/6] Reconciling fact records...", flush=True)

            cur.execute("SELECT COUNT(*) FROM fact_sales")
            gold_sales = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*)
                FROM fact_customer_activity
            """)
            gold_activity = cur.fetchone()[0]

            if source_sales != gold_sales:
                raise RuntimeError("Sales count mismatch")

            if source_activity != gold_activity:
                raise RuntimeError("Activity count mismatch")

            for silver, gold, key in [
                ("silver_sales", "fact_sales", "transaction_id"),
                (
                    "silver_customer_activity",
                    "fact_customer_activity",
                    "event_id"
                )
            ]:
                cur.execute(f"""
                    SELECT COUNT(*)
                    FROM {silver} s
                    WHERE NOT EXISTS (
                        SELECT 1 FROM {gold} g
                        WHERE g.{key} = s.{key}
                    )
                """)

                if cur.fetchone()[0]:
                    raise RuntimeError(f"Missing facts: {gold}")

            print("[5/6] Verifying revenue totals...", flush=True)

            cur.execute("""
                SELECT
                    NVL(SUM(gross_amount), 0),
                    NVL(SUM(net_amount), 0),
                    NVL(SUM(quantity), 0)
                FROM silver_sales
            """)

            silver_totals = cur.fetchone()

            cur.execute("""
                SELECT
                    NVL(SUM(gross_amount), 0),
                    NVL(SUM(net_amount), 0),
                    NVL(SUM(quantity), 0)
                FROM fact_sales
            """)

            gold_totals = cur.fetchone()

            if silver_totals != gold_totals:
                raise RuntimeError("Revenue reconciliation failed")

            conn.commit()

            print("[6/6] Database committed", flush=True)

        except BaseException:
            conn.rollback()
            raise


report = {
    "project": "RetailX",
    "layer": "GOLD",
    "silver_sales": source_sales,
    "gold_sales": gold_sales,
    "silver_activity": source_activity,
    "gold_activity": gold_activity,
    "new_sales_inserted": inserted_sales,
    "new_activity_inserted": inserted_activity,
    "gross_revenue": float(gold_totals[0]),
    "net_revenue": float(gold_totals[1]),
    "total_discount": float(
        gold_totals[0] - gold_totals[1]
    ),
    "units_sold": int(gold_totals[2]),
    "reconciled": True,
    "execution_seconds": round(
        time.perf_counter() - start, 2
    )
}

output = REPORTS / "gold_facts_report.json"

output.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(json.dumps(report, indent=4))
print("[SUCCESS] Gold fact tables loaded")
