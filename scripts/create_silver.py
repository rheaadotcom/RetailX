
import sys
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

SQL_FILE = ROOT / "sql" / "02_silver_schema.sql"

EXPECTED_TABLES = {
    "SILVER_CUSTOMERS",
    "SILVER_PRODUCTS",
    "SILVER_STORES",
    "SILVER_SUPPLIERS",
    "SILVER_SALES",
    "SILVER_CUSTOMER_ACTIVITY",
    "SILVER_PROCESSING_LOG"
}


def main():

    statements = [
        statement.strip()
        for statement in SQL_FILE.read_text(
            encoding="utf-8"
        ).split(";")
        if statement.strip()
    ]

    print("=" * 60)
    print("RETAILX - SILVER LAYER SETUP")
    print("=" * 60)

    with get_connection() as connection:

        with connection.cursor() as cursor:

            for statement in statements:

                try:

                    cursor.execute(statement)

                    print(
                        "[SUCCESS]",
                        statement.split()[2]
                    )

                except oracledb.DatabaseError as exc:

                    error = exc.args[0]

                    if error.code == 955:
                        print(
                            "[INFO] Object already exists:",
                            statement.split()[2]
                        )
                    else:
                        raise

            cursor.execute("""
                SELECT table_name
                FROM user_tables
                WHERE table_name LIKE 'SILVER_%'
                ORDER BY table_name
            """)

            tables = {
                row[0]
                for row in cursor.fetchall()
            }

            missing = EXPECTED_TABLES - tables

            print("\nSILVER TABLES")

            for table in sorted(tables):
                print("-", table)

            if missing:
                raise RuntimeError(
                    f"Missing tables: {sorted(missing)}"
                )

            print("\n[SUCCESS] Silver schema created")
            print("Expected tables:", len(EXPECTED_TABLES))


if __name__ == "__main__":
    main()
