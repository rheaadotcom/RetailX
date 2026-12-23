
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

TABLES = [
    "RAW_SALES",
    "RAW_CUSTOMERS",
    "RAW_PRODUCTS",
    "RAW_STORES",
    "RAW_SUPPLIERS",
    "RAW_CUSTOMER_ACTIVITY"
]

total = 0

with get_connection() as connection:

    with connection.cursor() as cursor:

        print("=" * 50)
        print("RETAILX - BRONZE VERIFICATION")
        print("=" * 50)

        for table in TABLES:

            cursor.execute(
                f"SELECT COUNT(*) FROM {table}"
            )

            count = cursor.fetchone()[0]

            total += count

            print(f"{table:<25} {count:>10,}")

        cursor.execute("""
            SELECT COUNT(*), NVL(SUM(record_count), 0)
            FROM etl_file_registry
            WHERE status = 'COMPLETED'
        """)

        files, registered_records = cursor.fetchone()

        print("-" * 50)
        print("Total Oracle records:", f"{total:,}")
        print("Registered records:", f"{registered_records:,}")
        print("Registered files:", files)

        if total != registered_records:
            raise RuntimeError("Bronze reconciliation failed")

        print("[SUCCESS] Bronze reconciliation passed")
