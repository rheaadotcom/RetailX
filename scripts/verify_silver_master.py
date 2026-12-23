
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

ENTITIES = [
    "customers",
    "products",
    "stores",
    "suppliers"
]

with get_connection() as connection:

    with connection.cursor() as cursor:

        print("=" * 65)
        print("RETAILX - MASTER DATA RECONCILIATION")
        print("=" * 65)

        print(
            f"{'ENTITY':<15}"
            f"{'BRONZE':>12}"
            f"{'SILVER':>12}"
            f"{'REJECTED':>12}"
        )

        for entity in ENTITIES:

            cursor.execute(
                f"SELECT COUNT(*) FROM raw_{entity}"
            )
            bronze = cursor.fetchone()[0]

            cursor.execute(
                f"SELECT COUNT(*) FROM silver_{entity}"
            )
            silver = cursor.fetchone()[0]

            cursor.execute(f"""
                SELECT COUNT(*)
                FROM raw_{entity} r
                WHERE EXISTS (
                    SELECT 1
                    FROM etl_reject_log e
                    WHERE e.file_id = r.file_id
                      AND e.source_row = r.source_row
                      AND e.reason_code IN (
                          'MISSING_ID',
                          'INVALID_ID_LENGTH',
                          'DUPLICATE_ID'
                      )
                )
            """)

            rejected = cursor.fetchone()[0]

            print(
                f"{entity:<15}"
                f"{bronze:>12,}"
                f"{silver:>12,}"
                f"{rejected:>12,}"
            )

            if bronze != silver + rejected:
                raise RuntimeError(
                    f"Reconciliation failed: {entity}"
                )

        print("-" * 65)
        print("[SUCCESS] Master reconciliation passed")
