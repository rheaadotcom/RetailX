
import csv
import json
import sys
import uuid
import hashlib
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import get_connection

RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"

REPORTS.mkdir(parents=True, exist_ok=True)

BATCH_SIZE = 1000

TABLE_MAPPING = {
    "customers.csv": "RAW_CUSTOMERS",
    "products.csv": "RAW_PRODUCTS",
    "stores.csv": "RAW_STORES",
    "suppliers.csv": "RAW_SUPPLIERS",
    "customer_activity.jsonl": "RAW_CUSTOMER_ACTIVITY"
}


def get_target_table(file):

    name = file.name.lower()

    if name.startswith("sales_") and name.endswith(".csv"):
        return "RAW_SALES"

    return TABLE_MAPPING.get(name)


def calculate_hash(file):

    checksum = hashlib.sha256()

    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            checksum.update(chunk)

    return checksum.hexdigest()


def read_records(file):

    if file.suffix.lower() == ".csv":

        with file.open(
            encoding="utf-8-sig",
            newline=""
        ) as stream:

            reader = csv.reader(stream)
            headers = next(reader, None)

            if headers is None:
                return

            for index, row in enumerate(reader, start=2):

                if (
                    len(row) != len(headers)
                    or len(set(headers)) != len(headers)
                ):
                    payload = {
                        "_headers": headers,
                        "_values": row
                    }
                else:
                    payload = dict(zip(headers, row))

                yield index, json.dumps(
                    payload,
                    ensure_ascii=False
                )

    elif file.suffix.lower() == ".jsonl":

        with file.open(encoding="utf-8-sig") as stream:

            for index, line in enumerate(stream, start=1):

                yield index, line.rstrip("\r\n")


def ingest_file(connection, file, table, batch_id):

    file_hash = calculate_hash(file)

    with connection.cursor() as cursor:

        # Check whether this file has already been loaded.
        cursor.execute("""
            SELECT file_id
            FROM etl_file_registry
            WHERE file_hash = :file_hash
              AND status = 'COMPLETED'
        """, file_hash=file_hash)

        if cursor.fetchone():

            print(f"[SKIPPED] {file.name}")

            return {
                "file": file.name,
                "status": "SKIPPED",
                "records": 0
            }

        # Register the source file.
        file_id_var = cursor.var(oracledb.DB_TYPE_NUMBER)

        cursor.execute("""
            INSERT INTO etl_file_registry (
                batch_id,
                file_name,
                file_hash,
                target_table,
                status
            )
            VALUES (
                :batch_id,
                :file_name,
                :file_hash,
                :target_table,
                'RUNNING'
            )
            RETURNING file_id INTO :file_id
        """, {
            "batch_id": batch_id,
            "file_name": str(file.relative_to(RAW)),
            "file_hash": file_hash,
            "target_table": table,
            "file_id": file_id_var
        })

        file_id = int(file_id_var.getvalue()[0])

        insert_sql = f"""
            INSERT INTO {table} (
                file_id,
                source_row,
                raw_payload
            )
            VALUES (:1, :2, :3)
        """

        cursor.setinputsizes(
            oracledb.DB_TYPE_NUMBER,
            oracledb.DB_TYPE_NUMBER,
            oracledb.DB_TYPE_CLOB
        )

        buffer = []
        count = 0

        for source_row, payload in read_records(file):

            buffer.append(
                (file_id, source_row, payload)
            )

            if len(buffer) >= BATCH_SIZE:

                cursor.executemany(insert_sql, buffer)

                count += len(buffer)
                buffer.clear()

        if buffer:

            cursor.executemany(insert_sql, buffer)

            count += len(buffer)

        # Verify inserted record count.
        with connection.cursor() as verify:

            verify.execute(
                f"SELECT COUNT(*) FROM {table} "
                "WHERE file_id = :file_id",
                file_id=file_id
            )

            actual_count = verify.fetchone()[0]

            if actual_count != count:
                raise RuntimeError(
                    f"Record reconciliation failed: {file.name}"
                )

            verify.execute("""
                UPDATE etl_file_registry
                SET record_count = :record_count,
                    status = 'COMPLETED',
                    loaded_at = SYSTIMESTAMP
                WHERE file_id = :file_id
            """, {
                "record_count": count,
                "file_id": file_id
            })

        connection.commit()

        print(f"[SUCCESS] {file.name}: {count:,} records")

        return {
            "file": file.name,
            "table": table,
            "status": "COMPLETED",
            "records": count
        }


def main():

    if not RAW.exists():
        raise FileNotFoundError(f"Missing directory: {RAW}")

    files = sorted(
        file for file in RAW.rglob("*")
        if file.is_file()
        and file.suffix.lower() in {".csv", ".jsonl"}
    )

    if not files:
        raise RuntimeError("No source files found")

    batch_id = uuid.uuid4().hex

    results = []

    loaded_files = 0
    skipped_files = 0
    failed_files = 0
    unmapped_files = 0
    total_records = 0

    print("=" * 60)
    print("RETAILX - ORACLE BRONZE INGESTION")
    print("=" * 60)

    print("Batch ID:", batch_id)
    print("Files discovered:", len(files))

    with get_connection() as connection:

        with connection.cursor() as cursor:

            cursor.execute("""
                INSERT INTO etl_batch_log (
                    batch_id,
                    status
                )
                VALUES (:batch_id, 'RUNNING')
            """, batch_id=batch_id)

        connection.commit()

        for file in files:

            table = get_target_table(file)

            if not table:

                unmapped_files += 1

                print(f"[UNMAPPED] {file.name}")

                results.append({
                    "file": file.name,
                    "status": "UNMAPPED",
                    "records": 0
                })

                continue

            try:

                result = ingest_file(
                    connection,
                    file,
                    table,
                    batch_id
                )

                results.append(result)

                if result["status"] == "SKIPPED":

                    skipped_files += 1

                else:

                    loaded_files += 1
                    total_records += result["records"]

            except Exception as error:

                connection.rollback()

                failed_files += 1

                print(f"[FAILED] {file.name}: {error}")

                results.append({
                    "file": file.name,
                    "status": "FAILED",
                    "error": str(error)
                })

        status = (
            "COMPLETED"
            if failed_files == 0 and unmapped_files == 0
            else "PARTIAL"
        )

        with connection.cursor() as cursor:

            cursor.execute("""
                UPDATE etl_batch_log
                SET completed_at = SYSTIMESTAMP,
                    status = :status,
                    total_files = :total_files,
                    total_records = :total_records
                WHERE batch_id = :batch_id
            """, {
                "status": status,
                "total_files": loaded_files,
                "total_records": total_records,
                "batch_id": batch_id
            })

        connection.commit()

    report = {
        "project": "RetailX",
        "layer": "BRONZE",
        "batch_id": batch_id,
        "status": status,
        "files_discovered": len(files),
        "files_loaded": loaded_files,
        "files_skipped": skipped_files,
        "files_failed": failed_files,
        "files_unmapped": unmapped_files,
        "records_loaded": total_records,
        "file_results": results
    }

    output = REPORTS / "bronze_ingestion_report.json"

    output.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    print("\n" + "=" * 60)
    print("BRONZE INGESTION SUMMARY")
    print("=" * 60)

    print("Status:", status)
    print("Files discovered:", len(files))
    print("Files loaded:", loaded_files)
    print("Files skipped:", skipped_files)
    print("Files failed:", failed_files)
    print("Files unmapped:", unmapped_files)
    print("Records loaded:", f"{total_records:,}")
    print("Report saved:", output)

    if status != "COMPLETED":
        sys.exit(1)


if __name__ == "__main__":
    main()
