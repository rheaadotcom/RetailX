
import sys
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

SQL_FILE = ROOT / "sql" / "01_bronze_schema.sql"


def main():

    sql = SQL_FILE.read_text(encoding="utf-8")

    statements = [
        statement.strip()
        for statement in sql.split(";")
        if statement.strip()
    ]

    print("=" * 55)
    print("RETAILX - ORACLE BRONZE LAYER SETUP")
    print("=" * 55)

    with get_connection() as connection:

        with connection.cursor() as cursor:

            for statement in statements:

                try:
                    cursor.execute(statement)

                    table_name = statement.split()[2]

                    print(
                        f"[SUCCESS] Created {table_name}"
                    )

                except oracledb.DatabaseError as exc:

                    error = exc.args[0]

                    if error.code == 955:
                        print(
                            "[INFO] Object already exists"
                        )
                    else:
                        raise

            cursor.execute("""
                SELECT table_name
                FROM user_tables
                ORDER BY table_name
            """)

            tables = [
                row[0] for row in cursor.fetchall()
            ]

            expected = {
                "ETL_BATCH_LOG",
                "ETL_FILE_REGISTRY",
                "ETL_REJECT_LOG",
                "RAW_SALES",
                "RAW_CUSTOMERS",
                "RAW_PRODUCTS",
                "RAW_STORES",
                "RAW_SUPPLIERS",
                "RAW_CUSTOMER_ACTIVITY"
            }

            missing = expected - set(tables)

            print("\nDATABASE TABLES")

            for table in tables:
                print("-", table)

            if missing:
                raise RuntimeError(
                    f"Missing tables: {sorted(missing)}"
                )

            print("\nExpected tables:", len(expected))
            print("[SUCCESS] All Bronze tables exist")


if __name__ == "__main__":
    main()
