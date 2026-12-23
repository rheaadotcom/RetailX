
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

SQL_FILE = ROOT / "sql" / "03_clean_master_data.sql"


def main():

    print("=" * 60)
    print("RETAILX - SILVER MASTER DATA CLEANING")
    print("=" * 60)

    with get_connection() as connection:

        with connection.cursor() as cursor:

            # Check expected source keys before cleaning.
            for entity in [
                "customers", "products",
                "stores", "suppliers"
            ]:

                key = entity[:-1] + "_id"

                cursor.execute(f"""
                    SELECT COUNT(*),
                           COUNT(JSON_VALUE(
                               raw_payload, '$.{key}'
                               NULL ON ERROR
                           ))
                    FROM raw_{entity}
                """)

                total, matched = cursor.fetchone()

                print(
                    f"{entity}: {matched:,}/{total:,}"
                    f" records contain {key}"
                )

                if total == 0 or matched == 0:
                    raise RuntimeError(
                        f"Verify source data and key: {key}"
                    )

            # Compile PL/SQL procedure.
            cursor.execute(
                SQL_FILE.read_text(encoding="utf-8")
            )

            cursor.execute("""
                SELECT line, position, text
                FROM user_errors
                WHERE name = 'CLEAN_MASTER_DATA'
                  AND type = 'PROCEDURE'
                  AND attribute = 'ERROR'
                ORDER BY sequence
            """)

            errors = cursor.fetchall()

            if errors:

                for error in errors:
                    print(error)

                raise RuntimeError(
                    "PL/SQL compilation failed"
                )

            print("[SUCCESS] PL/SQL procedure compiled")

            cursor.callproc("DBMS_OUTPUT.ENABLE")

            try:

                cursor.callproc("CLEAN_MASTER_DATA")

                line = cursor.var(str, size=32767)
                status = cursor.var(int)

                while True:

                    cursor.callproc(
                        "DBMS_OUTPUT.GET_LINE",
                        [line, status]
                    )

                    if status.getvalue() != 0:
                        break

                    print(line.getvalue())

                connection.commit()

            except Exception:

                connection.rollback()
                raise

    print("\n[SUCCESS] Master data cleaning completed")


if __name__ == "__main__":
    main()
