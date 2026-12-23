
import json
import os
import sys
import hashlib
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StructType
from pyspark.sql.window import Window

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CURATED = ROOT / "data" / "curated"
QUARANTINE = ROOT / "data" / "quarantine"
REPORTS = ROOT / "reports"

for folder in [CURATED, QUARANTINE, REPORTS]:
    folder.mkdir(parents=True, exist_ok=True)

os.environ["PYSPARK_PYTHON"] = sys.executable
os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"


def create_spark():
    return (
        SparkSession.builder
        .appName("RetailX-CustomerActivity")
        .master("local[2]")
        .config("spark.driver.memory", "1g")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.session.timeZone", "Asia/Kolkata")
        .config("spark.sql.ansi.enabled", "false")
        .getOrCreate()
    )


def flatten_columns(schema, prefix=""):
    columns = []

    for field in schema.fields:
        name = field.name
        full_name = f"{prefix}.{name}" if prefix else name

        if isinstance(field.dataType, StructType):
            columns.extend(
                flatten_columns(field.dataType, full_name)
            )
        else:
            quoted = ".".join(
                f"`{part}`"
                for part in full_name.split(".")
            )

            columns.append(
                F.col(quoted).alias(
                    full_name.replace(".", "_")
                )
            )

    return columns


def main():

    files = sorted(RAW.rglob("customer_activity.jsonl"))

    if len(files) != 1:
        raise ValueError(
            f"Expected one customer activity file, "
            f"found {len(files)}"
        )

    source = files[0]

    batch_id = hashlib.sha256(
        source.read_bytes()
    ).hexdigest()

    spark = create_spark()
    spark.sparkContext.setLogLevel("ERROR")

    try:

        print("=" * 55)
        print("RETAILX - PYSPARK EVENT TRANSFORMATION")
        print("=" * 55)

        # Read original JSON records.
        with source.open(encoding="utf-8") as file:
            lines = [
                (index, line.rstrip("\r\n"))
                for index, line in enumerate(file, start=1)
            ]

        if not lines:
            raise ValueError("Customer activity file is empty")

        raw = spark.createDataFrame(
            lines, ["source_row", "original_payload"]
        )

        print("[SUCCESS] Raw JSON records loaded")

        # Infer JSON schema.
        schema = spark.read.option(
            "columnNameOfCorruptRecord",
            "_corrupt_record"
        ).json(
            raw.select("original_payload")
            .rdd.map(lambda row: row[0])
        ).schema

        required = {
            "event_id",
            "event_ts",
            "customer_id",
            "event_type"
        }

        missing = required - set(schema.fieldNames())

        if missing:
            raise ValueError(
                f"Missing event fields: {sorted(missing)}"
            )

        print("[SUCCESS] JSON schema validated")

        # Parse JSON records.
        parsed = raw.withColumn(
            "event",
            F.from_json(
                F.col("original_payload"),
                schema,
                {
                    "mode": "PERMISSIVE",
                    "columnNameOfCorruptRecord":
                        "_corrupt_record"
                }
            )
        )

        events = parsed.select(
            "source_row",
            "original_payload",
            F.col("event").isNull().alias("parse_failed"),
            "event.*"
        )

        # Flatten nested JSON structures.
        events = events.select(
            *flatten_columns(events.schema)
        )

        if "_corrupt_record" not in events.columns:
            events = events.withColumn(
                "_corrupt_record",
                F.lit(None).cast("string")
            )

        events = (
            events
            .withColumn(
                "event_id",
                F.trim(F.col("event_id").cast("string"))
            )
            .withColumn(
                "event_timestamp",
                F.to_timestamp("event_ts")
            )
            .withColumn(
                "source_file",
                F.lit(str(source.relative_to(RAW)))
            )
            .withColumn(
                "batch_id",
                F.lit(batch_id)
            )
        )

        print("[SUCCESS] Nested JSON flattened")

        # Validate event records.
        events = events.withColumn(
            "reason_code",
            F.when(
                F.col("parse_failed")
                | F.col("_corrupt_record").isNotNull(),
                "INVALID_JSON"
            )
            .when(
                F.col("event_id").isNull()
                | (F.col("event_id") == ""),
                "MISSING_EVENT_ID"
            )
            .when(
                F.col("event_timestamp").isNull(),
                "INVALID_TIMESTAMP"
            )
            .when(
                F.col("event_type").isNull()
                | (
                    F.trim(
                        F.col("event_type").cast("string")
                    ) == ""
                ),
                "MISSING_EVENT_TYPE"
            )
        )

        invalid = events.filter(
            F.col("reason_code").isNotNull()
        )

        candidates = events.filter(
            F.col("reason_code").isNull()
        )

        # Detect duplicate event IDs.
        window = Window.partitionBy(
            "event_id"
        ).orderBy("source_row")

        ranked = candidates.withColumn(
            "duplicate_rank",
            F.row_number().over(window)
        )

        duplicates = (
            ranked.filter(F.col("duplicate_rank") > 1)
            .drop("duplicate_rank")
            .withColumn(
                "reason_code",
                F.lit("DUPLICATE_EVENT_ID")
            )
        )

        # Accepted records.
        accepted = (
            ranked.filter(F.col("duplicate_rank") == 1)
            .drop(
                "duplicate_rank",
                "reason_code",
                "_corrupt_record",
                "parse_failed",
                "original_payload"
            )
        )

        # Rejected and duplicate records.
        rejected = invalid.unionByName(duplicates)

        print("[SUCCESS] Validation and deduplication completed")

        # Cache transformed data for repeated operations.
        accepted = accepted.cache()
        rejected = rejected.cache()

        # Record reconciliation.
        source_count = raw.count()
        accepted_count = accepted.count()
        rejected_count = rejected.count()

        reconciled = (
            source_count == accepted_count + rejected_count
        )

        if not reconciled:
            raise RuntimeError("Event reconciliation failed")

        print("[SUCCESS] Record reconciliation passed")

        # Define output directories.
        accepted_path = (
            CURATED / "customer_activity" / batch_id
        )

        rejected_path = (
            QUARANTINE / "customer_activity" / batch_id
        )

        accepted_path.mkdir(
            parents=True, exist_ok=True
        )

        rejected_path.mkdir(
            parents=True, exist_ok=True
        )

        # Windows-compatible Parquet writer.
        # PyArrow avoids Hadoop winutils.exe dependency.

        print("[INFO] Writing curated Parquet file...")

        accepted.toPandas().to_parquet(
            accepted_path / "part-00000.parquet",
            engine="pyarrow",
            compression="snappy",
            index=False
        )

        print("[SUCCESS] Curated Parquet generated")

        print("[INFO] Writing quarantine Parquet file...")

        rejected.toPandas().to_parquet(
            rejected_path / "part-00000.parquet",
            engine="pyarrow",
            compression="snappy",
            index=False
        )

        print("[SUCCESS] Quarantine Parquet generated")

        # Generate transformation report.
        report = {
            "project": "RetailX",
            "source_file": source.name,
            "batch_id": batch_id,
            "source_records": source_count,
            "accepted_records": accepted_count,
            "quarantined_records": rejected_count,
            "reconciled": reconciled,
            "output_format": "parquet",
            "output_writer": "pyarrow",
            "curated_path": str(accepted_path),
            "quarantine_path": str(rejected_path),
            "output_columns": accepted.columns
        }

        output = REPORTS / "spark_transformation_report.json"

        output.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8"
        )

        print("\n" + "=" * 55)
        print("TRANSFORMATION SUMMARY")
        print("=" * 55)

        print(json.dumps(report, indent=4))

        print("\nReport saved:", output)

        print("\nCURATED DATA SCHEMA")
        accepted.printSchema()

        accepted.unpersist()
        rejected.unpersist()

        print("\n[SUCCESS] RetailX transformation completed")

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
