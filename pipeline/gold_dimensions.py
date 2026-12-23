
import sys
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

start = time.perf_counter()

REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

print("=" * 60)
print("RETAILX - GOLD DIMENSION LOADING")
print("=" * 60)

with get_connection() as conn:
    with conn.cursor() as cur:

        try:

            # 1. Verify Silver reports

            for entity in ["sales", "activity"]:

                path = REPORTS / f"silver_{entity}_report.json"

                if not path.exists():
                    raise RuntimeError(f"Missing report: {path}")

                report = json.loads(
                    path.read_text(encoding="utf-8")
                )

                if report.get("reconciled") is not True:
                    raise RuntimeError(
                        f"Silver {entity} reconciliation failed"
                    )

            # 2. Date dimension

            print("[1/7] Loading date dimension...", flush=True)

            cur.execute("""
                MERGE INTO dim_date t
                USING (
                    SELECT first_date + LEVEL - 1 AS d
                    FROM (
                        SELECT MIN(d) first_date,
                               MAX(d) last_date
                        FROM (
                            SELECT TRUNC(
                                CAST(transaction_ts AS DATE)
                            ) d
                            FROM silver_sales

                            UNION ALL

                            SELECT TRUNC(
                                CAST(event_timestamp AS DATE)
                            )
                            FROM silver_customer_activity
                        )
                    )
                    WHERE first_date IS NOT NULL
                    CONNECT BY LEVEL <=
                        last_date - first_date + 1
                ) s
                ON (t.full_date = s.d)

                WHEN NOT MATCHED THEN INSERT (
                    date_key, full_date,
                    day_number, month_number,
                    month_name, quarter_number,
                    year_number, day_name, is_weekend
                )
                VALUES (
                    TO_NUMBER(TO_CHAR(s.d, 'YYYYMMDD')),
                    s.d,
                    EXTRACT(DAY FROM s.d),
                    EXTRACT(MONTH FROM s.d),
                    TO_CHAR(s.d, 'FMMonth',
                        'NLS_DATE_LANGUAGE=English'),
                    TO_NUMBER(TO_CHAR(s.d, 'Q')),
                    EXTRACT(YEAR FROM s.d),
                    TO_CHAR(s.d, 'FMDay',
                        'NLS_DATE_LANGUAGE=English'),
                    CASE
                        WHEN s.d - TRUNC(s.d, 'IW') >= 5
                        THEN 1 ELSE 0
                    END
                )
            """)

            # 3. Customer dimension and SCD Type 2

            print("[2/7] Loading customers (SCD2)...", flush=True)

            cur.execute("""
                MERGE INTO dim_customer t
                USING (
                    SELECT 0 customer_key FROM dual
                ) s
                ON (t.customer_key = s.customer_key)

                WHEN NOT MATCHED THEN INSERT (
                    customer_key, customer_id,
                    effective_from, is_current
                )
                VALUES (
                    0, '__UNKNOWN__',
                    TIMESTAMP '1900-01-01 00:00:00', 1
                )
            """)

            cur.execute("SELECT LOCALTIMESTAMP FROM dual")
            effective_time = cur.fetchone()[0]

            cur.execute("""
                UPDATE dim_customer d
                SET effective_to = :effective_time,
                    is_current = 0
                WHERE d.is_current = 1
                  AND d.customer_key != 0
                  AND EXISTS (
                      SELECT 1
                      FROM silver_customers s
                      WHERE s.customer_id = d.customer_id
                        AND (
                            DBMS_LOB.COMPARE(
                                d.customer_payload,
                                s.customer_payload
                            ) != 0
                            OR (
                                d.customer_payload IS NULL
                                AND s.customer_payload IS NOT NULL
                            )
                            OR (
                                d.customer_payload IS NOT NULL
                                AND s.customer_payload IS NULL
                            )
                        )
                  )
            """, effective_time=effective_time)

            expired = cur.rowcount

            cur.execute("""
                INSERT INTO dim_customer (
                    customer_id,
                    customer_payload,
                    effective_from,
                    is_current
                )
                SELECT
                    s.customer_id,
                    s.customer_payload,
                    CASE
                        WHEN EXISTS (
                            SELECT 1
                            FROM dim_customer h
                            WHERE h.customer_id = s.customer_id
                        )
                        THEN :effective_time
                        ELSE TIMESTAMP '1900-01-01 00:00:00'
                    END,
                    1
                FROM silver_customers s
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM dim_customer d
                    WHERE d.customer_id = s.customer_id
                      AND d.is_current = 1
                )
            """, effective_time=effective_time)

            inserted = cur.rowcount

            # 4. Product, store and supplier dimensions

            for index, entity in enumerate(
                ["product", "store", "supplier"], start=3
            ):

                print(
                    f"[{index}/7] Loading {entity}s...",
                    flush=True
                )

                cur.execute(f"""
                    MERGE INTO dim_{entity} t
                    USING silver_{entity}s s

                    ON (
                        t.{entity}_id = s.{entity}_id
                    )

                    WHEN MATCHED THEN UPDATE SET
                        t.{entity}_payload = s.{entity}_payload,
                        t.updated_at = SYSTIMESTAMP

                    WHEN NOT MATCHED THEN INSERT (
                        {entity}_id,
                        {entity}_payload
                    )
                    VALUES (
                        s.{entity}_id,
                        s.{entity}_payload
                    )
                """)

            # 5. Channel dimension

            print("[6/7] Loading channels...", flush=True)

            cur.execute("""
                MERGE INTO dim_channel t
                USING (
                    SELECT DISTINCT channel
                    FROM silver_sales
                    WHERE channel IS NOT NULL
                ) s
                ON (t.channel_name = s.channel)

                WHEN NOT MATCHED THEN INSERT (
                    channel_name
                )
                VALUES (s.channel)
            """)

            # 6. Payment dimension

            print("[7/7] Loading payment methods...", flush=True)

            cur.execute("""
                MERGE INTO dim_payment t
                USING (
                    SELECT DISTINCT payment_method
                    FROM silver_sales
                    WHERE payment_method IS NOT NULL
                ) s
                ON (t.payment_method = s.payment_method)

                WHEN NOT MATCHED THEN INSERT (
                    payment_method
                )
                VALUES (s.payment_method)
            """)

            # 7. Verification

            counts = {}

            for table in [
                "dim_date",
                "dim_customer",
                "dim_product",
                "dim_store",
                "dim_supplier",
                "dim_channel",
                "dim_payment"
            ]:

                cur.execute(f"SELECT COUNT(*) FROM {table}")
                counts[table] = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*)
                FROM (
                    SELECT customer_id
                    FROM dim_customer
                    GROUP BY customer_id
                    HAVING SUM(is_current) != 1
                )
            """)

            invalid = cur.fetchone()[0]

            if invalid:
                raise RuntimeError("SCD2 validation failed")

            cur.execute("""
                SELECT COUNT(*)
                FROM dim_customer
                WHERE is_current = 1
                  AND customer_key != 0
            """)

            current_customers = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM silver_customers")

            if current_customers != cur.fetchone()[0]:
                raise RuntimeError("Customer reconciliation failed")

            cur.execute("""
                SELECT COUNT(*)
                FROM dim_customer
                WHERE is_current = 0
            """)

            historical = cur.fetchone()[0]

            conn.commit()

        except BaseException:
            conn.rollback()
            raise

report = {
    "project": "RetailX",
    "layer": "GOLD",
    "dimension_counts": counts,
    "current_customers": current_customers,
    "historical_versions": historical,
    "expired_versions_this_run": expired,
    "inserted_versions_this_run": inserted,
    "scd_type_2_valid": invalid == 0,
    "execution_seconds": round(
        time.perf_counter() - start, 2
    )
}

output = REPORTS / "gold_dimensions_report.json"

output.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(json.dumps(report, indent=4))
print("[SUCCESS] Gold dimensions loaded")
