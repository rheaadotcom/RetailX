
import sys
import os
import json
import boto3
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

BUCKET = os.environ["RETAILX_S3_BUCKET"]
REGION = "ap-south-1"

s3 = boto3.client("s3", region_name=REGION)

EXPORT = ROOT / "data" / "cloud_export"
EXPORT.mkdir(parents=True, exist_ok=True)

QUERIES = {
    "fact_sales": """
        SELECT date_key, product_key, store_key,
               channel_key, payment_key, quantity,
               unit_price, discount_pct, gross_amount,
               discount_amount, net_amount
        FROM fact_sales
    """,
    "fact_customer_activity": """
        SELECT date_key, event_timestamp, event_type,
               device_os, device_type, event_count
        FROM fact_customer_activity
    """,
    "dim_date": "SELECT * FROM dim_date",
    "dim_product": """
        SELECT product_key, product_id FROM dim_product
    """,
    "dim_store": """
        SELECT store_key, store_id FROM dim_store
    """,
    "dim_channel": "SELECT * FROM dim_channel",
    "dim_payment": "SELECT * FROM dim_payment"
}

print("RETAILX - CLOUD EXPORT", flush=True)

s3.head_bucket(Bucket=BUCKET)

results = {}

with get_connection() as conn:
    with conn.cursor() as cur:
        for name, query in QUERIES.items():

            print(f"Exporting {name}...", flush=True)

            cur.execute(query)

            columns = [
                c[0].lower() for c in cur.description
            ]

            df = pd.DataFrame(
                cur.fetchall(), columns=columns
            )

            path = EXPORT / f"{name}.parquet"

            df.to_parquet(
                path,
                engine="pyarrow",
                compression="snappy",
                index=False
            )

            key = f"gold/{name}/data.parquet"

            s3.upload_file(str(path), BUCKET, key)

            remote = s3.head_object(
                Bucket=BUCKET, Key=key
            )

            if remote["ContentLength"] != path.stat().st_size:
                raise RuntimeError("Upload size mismatch")

            results[name] = {
                "records": len(df),
                "s3_uri": f"s3://{BUCKET}/{key}"
            }

            print(
                f"[UPLOADED] {name}: {len(df):,} records",
                flush=True
            )

analytics = ROOT / "reports" / "business_analytics.json"

if analytics.exists():
    s3.upload_file(
        str(analytics),
        BUCKET,
        "analytics/business_analytics.json"
    )

reports = ROOT / "reports"
reports.mkdir(exist_ok=True)

report = {
    "project": "RetailX",
    "bucket": BUCKET,
    "tables_exported": len(results),
    "tables": results
}

(reports / "cloud_export_report.json").write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(json.dumps(report, indent=4))
print("[SUCCESS] Cloud export completed")
