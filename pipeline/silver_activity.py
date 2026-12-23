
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
print("RETAILX - SILVER ACTIVITY PIPELINE")
print("=" * 60)

with get_connection() as conn:

    with conn.cursor() as cur:

        print("[1/5] Compiling SQL...", flush=True)

        for filename in [
            "06_activity_validation_view.sql",
            "07_clean_activity.sql"
        ]:

            sql = (
                ROOT / "sql" / filename
            ).read_text(encoding="utf-8")

            cur.execute(sql)
            print("[SUCCESS]", filename, flush=True)

        cur.execute("""
            SELECT name, line, position, text
            FROM user_errors
            WHERE name IN (
                'CLEAN_ACTIVITY',
                'VW_ACTIVITY_VALIDATION'
            )
            AND attribute = 'ERROR'
        """)

        errors = cur.fetchall()

        if errors:
            for error in errors:
                print(error)

            raise RuntimeError("Compilation failed")

        print("[2/5] Checking raw events...", flush=True)

        cur.execute("""
            SELECT COUNT(*) FROM raw_customer_activity
        """)

        source = cur.fetchone()[0]

        if source == 0:
            raise RuntimeError("No raw activity records")

        print(f"Source events: {source:,}")

        try:

            print("[3/5] Cleaning activity...", flush=True)

            cur.callproc("CLEAN_ACTIVITY")

            print("[4/5] Reconciling events...", flush=True)

            cur.execute("""
                SELECT COUNT(*)
                FROM silver_customer_activity
            """)

            accepted = cur.fetchone()[0]

            cur.execute("""
                SELECT rejection_reason, COUNT(*)
                FROM vw_activity_validation
                WHERE rejection_reason IS NOT NULL
                GROUP BY rejection_reason
            """)

            reasons = dict(cur.fetchall())
            rejected = sum(reasons.values())

            reconciled = source == accepted + rejected

            if not reconciled:
                raise RuntimeError("Reconciliation failed")

            cur.execute("""
                SELECT event_type, COUNT(*)
                FROM silver_customer_activity
                GROUP BY event_type
            """)

            events = dict(cur.fetchall())

            conn.commit()

            print("[5/5] Database committed", flush=True)

        except BaseException:
            conn.rollback()
            raise

report = {
    "project": "RetailX",
    "layer": "SILVER",
    "entity": "customer_activity",
    "source_records": source,
    "accepted_records": accepted,
    "rejected_records": rejected,
    "reconciled": reconciled,
    "event_breakdown": events,
    "rejection_breakdown": reasons,
    "execution_seconds": round(
        time.perf_counter() - start, 2
    )
}

output = REPORTS / "silver_activity_report.json"

output.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(json.dumps(report, indent=4))
print("[SUCCESS] Activity pipeline completed")
