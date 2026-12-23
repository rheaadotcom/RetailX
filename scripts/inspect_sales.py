
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

with get_connection() as connection:

    with connection.cursor() as cursor:

        cursor.execute("SELECT COUNT(*) FROM raw_sales")
        print("Total raw sales:", cursor.fetchone()[0])

        cursor.execute("""
            SELECT raw_payload
            FROM raw_sales
            FETCH FIRST 1 ROW ONLY
        """)

        row = cursor.fetchone()

        if not row:
            raise RuntimeError("RAW_SALES is empty")

        payload = row[0]

        if hasattr(payload, "read"):
            payload = payload.read()

        record = json.loads(payload)

        print("\nSALES COLUMN NAMES")

        for key in record:
            print("-", key)

        print("\nNUMERIC AND DATE SAMPLE")

        for key, value in record.items():

            if any(word in key.lower() for word in [
                "date", "time", "quantity", "price",
                "discount", "gross", "net", "amount",
                "payment", "channel"
            ]):
                print(f"{key}: {value}")

        print("\nMASTER TABLE COUNTS")

        for table in [
            "silver_customers",
            "silver_products",
            "silver_stores",
            "silver_suppliers"
        ]:

            cursor.execute(f"SELECT COUNT(*) FROM {table}")

            print(table, cursor.fetchone()[0])

        print("\n[SUCCESS] Sales inspection completed")
