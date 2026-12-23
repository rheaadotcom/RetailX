
import os
import json
import time
import boto3
import pyarrow as pa
import pyarrow.parquet as pq

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BUCKET = os.environ["RETAILX_S3_BUCKET"]
REGION = "ap-south-1"
DATABASE = "retailx_analytics"

EXPORT = ROOT / "data" / "cloud_export"

athena = boto3.client("athena", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)

TABLES = [
    "fact_sales",
    "fact_customer_activity",
    "dim_date",
    "dim_product",
    "dim_store",
    "dim_channel",
    "dim_payment"
]


def athena_type(t):
    if pa.types.is_integer(t):
        return "BIGINT" if t.bit_width == 64 else "INT"

    if pa.types.is_float64(t):
        return "DOUBLE"

    if pa.types.is_float32(t):
        return "FLOAT"

    if pa.types.is_boolean(t):
        return "BOOLEAN"

    if pa.types.is_timestamp(t):
        return "TIMESTAMP"

    if pa.types.is_date(t):
        return "DATE"

    if pa.types.is_decimal(t):
        return f"DECIMAL({t.precision},{t.scale})"

    if pa.types.is_string(t) or pa.types.is_large_string(t):
        return "STRING"

    raise TypeError(f"Unsupported Parquet type: {t}")


def execute(sql):
    response = athena.start_query_execution(
        QueryString=sql,
        ResultConfiguration={
            "OutputLocation":
                f"s3://{BUCKET}/athena-results/"
        },
        WorkGroup="primary"
    )

    query_id = response["QueryExecutionId"]

    for _ in range(180):
        response = athena.get_query_execution(
            QueryExecutionId=query_id
        )

        status = response["QueryExecution"]["Status"]
        state = status["State"]

        if state == "SUCCEEDED":
            return query_id

        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(
                status.get("StateChangeReason", state)
            )

        time.sleep(2)

    athena.stop_query_execution(
        QueryExecutionId=query_id
    )

    raise TimeoutError("Athena query timed out")


print("=" * 60)
print("RETAILX - ATHENA AUTOMATION")
print("=" * 60)

for name in TABLES:
    if not (EXPORT / f"{name}.parquet").exists():
        raise FileNotFoundError(name)

    s3.head_object(
        Bucket=BUCKET,
        Key=f"gold/{name}/data.parquet"
    )

execute(
    f"CREATE DATABASE IF NOT EXISTS {DATABASE}"
)

results = {}

for name in TABLES:
    path = EXPORT / f"{name}.parquet"

    parquet = pq.ParquetFile(path)
    schema = parquet.schema_arrow

    columns = ",\n".join(
        f"`{field.name}` {athena_type(field.type)}"
        for field in schema
    )

    sql = f"""
    CREATE EXTERNAL TABLE IF NOT EXISTS
    {DATABASE}.{name} (
        {columns}
    )
    STORED AS PARQUET
    LOCATION 's3://{BUCKET}/gold/{name}/'
    """

    execute(sql)

    query_id = execute(
        f"SELECT COUNT(*) FROM {DATABASE}.{name}"
    )

    response = athena.get_query_results(
        QueryExecutionId=query_id
    )

    count = int(
        response["ResultSet"]["Rows"][1]
        ["Data"][0]["VarCharValue"]
    )

    expected = parquet.metadata.num_rows

    results[name] = {
        "parquet_records": expected,
        "athena_records": count,
        "reconciled": count == expected
    }

    print(
        f"[VERIFIED] {name}: {count:,} records"
        f" | Match: {count == expected}",
        flush=True
    )

report = {
    "project": "RetailX",
    "database": DATABASE,
    "bucket": BUCKET,
    "tables_created_or_verified": len(results),
    "tables": results,
    "reconciled": all(
        item["reconciled"]
        for item in results.values()
    )
}

reports = ROOT / "reports"
reports.mkdir(exist_ok=True)

(reports / "athena_report.json").write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(json.dumps(report, indent=4))

if not report["reconciled"]:
    raise RuntimeError("Reconciliation failed")

print("[SUCCESS] Athena integration completed")
