
import sys
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

REPORTS = ROOT / "reports"
REPORTS.mkdir(parents=True, exist_ok=True)

start = time.perf_counter()

print("=" * 60)
print("RETAILX - OPTIMIZED SILVER SALES PIPELINE")
print("=" * 60)

with get_connection() as conn:

    with conn.cursor() as cur:

        print("[1/6] Checking staging table...", flush=True)

        cur.execute("""
            SELECT COUNT(*) FROM stg_sales_validated
        """)

        staged = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM raw_sales")
        source = cur.fetchone()[0]

        if staged != source or source == 0:
            raise RuntimeError(
                "Invalid staging data. Run optimize_sales.py"
            )

        print(f"Staged records: {staged:,}", flush=True)

        print("[2/6] Compiling PL/SQL...", flush=True)

        sql = (
            ROOT / "sql" / "05_clean_sales.sql"
        ).read_text(encoding="utf-8")

        cur.execute(sql)

        cur.execute("""
            SELECT line, position, text
            FROM user_errors
            WHERE name = 'CLEAN_SALES'
              AND attribute = 'ERROR'
            ORDER BY sequence
        """)

        errors = cur.fetchall()

        if errors:
            for error in errors:
                print(error)

            raise RuntimeError("Compilation failed")

        try:

            print(
                "[3/6] Loading valid sales and rejects...",
                flush=True
            )

            cur.callproc("CLEAN_SALES")

            print("[4/6] Reconciling records...", flush=True)

            cur.execute("""
                SELECT COUNT(*) FROM silver_sales
            """)

            accepted = cur.fetchone()[0]

            cur.execute("""
                SELECT rejection_reason, COUNT(*)
                FROM stg_sales_validated
                WHERE rejection_reason IS NOT NULL
                GROUP BY rejection_reason
            """)

            reasons = dict(cur.fetchall())
            rejected = sum(reasons.values())

            reconciled = source == accepted + rejected

            if not reconciled:
                raise RuntimeError("Reconciliation failed")

            print("[5/6] Calculating revenue...", flush=True)

            cur.execute("""
                SELECT NVL(SUM(gross_amount), 0),
                       NVL(SUM(net_amount), 0)
                FROM silver_sales
            """)

            gross, net = cur.fetchone()

            conn.commit()

            print("[6/6] Database committed", flush=True)

        except BaseException:

            conn.rollback()
            raise

report = {
    "project": "RetailX",
    "layer": "SILVER",
    "entity": "sales",
    "source_records": source,
    "accepted_records": accepted,
    "rejected_records": rejected,
    "acceptance_rate": round(accepted / source * 100, 2),
    "reconciled": reconciled,
    "gross_revenue": float(gross),
    "net_revenue": float(net),
    "rejection_breakdown": reasons,
    "execution_seconds": round(
        time.perf_counter() - start, 2
    )
}

output = REPORTS / "silver_sales_report.json"

output.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print("\n" + json.dumps(report, indent=4))
print("\n[SUCCESS] Optimized sales pipeline completed")