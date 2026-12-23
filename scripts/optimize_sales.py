
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

start = time.perf_counter()

with get_connection() as conn:

    with conn.cursor() as cur:

        print("[1/4] Checking source records...", flush=True)

        cur.execute("SELECT COUNT(*) FROM raw_sales")
        source = cur.fetchone()[0]

        print(f"Raw sales: {source:,}", flush=True)

        if source == 0:
            raise RuntimeError("RAW_SALES is empty")

        print("[2/4] Preparing staging table...", flush=True)

        cur.execute("""
            SELECT COUNT(*)
            FROM user_tables
            WHERE table_name = 'STG_SALES_VALIDATED'
        """)

        if cur.fetchone()[0]:
            cur.execute("DROP TABLE stg_sales_validated PURGE")

        print("[3/4] Materializing validation results...", flush=True)

        cur.execute("""
            CREATE TABLE stg_sales_validated AS
            SELECT *
            FROM vw_sales_validation
        """)

        print("[4/4] Verifying staging records...", flush=True)

        cur.execute("""
            SELECT COUNT(*)
            FROM stg_sales_validated
        """)

        staged = cur.fetchone()[0]

        cur.execute("""
            SELECT rejection_reason, COUNT(*)
            FROM stg_sales_validated
            GROUP BY rejection_reason
        """)

        for reason, count in cur:
            print(reason or "ACCEPTED", count)

        if staged != source:
            raise RuntimeError("Staging reconciliation failed")

        print(f"Source records: {source:,}")
        print(f"Staged records: {staged:,}")

        print("[SUCCESS] Staging reconciliation passed")
        print(f"Time: {time.perf_counter()-start:.2f} seconds")
