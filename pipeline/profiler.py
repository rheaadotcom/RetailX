
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
REPORT_DIR = ROOT / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)


def file_hash(path):
    sha = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            sha.update(chunk)

    return sha.hexdigest()


def profile_file(path):

    result = {
        "filename": str(path.relative_to(RAW_DIR)),
        "size_bytes": path.stat().st_size,
        "sha256": file_hash(path)
    }

    try:
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, low_memory=False)

        elif path.suffix.lower() == ".jsonl":
            df = pd.read_json(path, lines=True)

        else:
            return None

        # Normalize nested values for duplicate analysis
        comparable = df.map(
            lambda value: json.dumps(
                value, sort_keys=True, default=str
            ) if isinstance(value, (dict, list))
            else value
        )

        result.update({
            "status": "PROFILED",
            "total_rows": len(df),
            "total_columns": len(df.columns),
            "columns": df.columns.tolist(),
            "data_types": {
                col: str(dtype)
                for col, dtype in df.dtypes.items()
            },
            "missing_values": df.isna().sum().to_dict(),
            "null_percentage": (
                df.isna().mean() * 100
            ).round(2).fillna(0).to_dict(),
            "duplicate_rows": int(
                comparable.duplicated().sum()
            )
        })

        print(f"[SUCCESS] {path.name}: {len(df)} rows")

    except Exception as error:
        result["status"] = "FAILED"
        result["error"] = str(error)

        print(f"[ERROR] {path.name}: {error}")

    return result


def main():

    print("=" * 55)
    print("RETAILX - DATA PROFILING ENGINE")
    print("=" * 55)

    files = sorted(
        path for path in RAW_DIR.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".csv", ".jsonl"}
    )

    if not files:
        print("No datasets found in data/raw/")
        return 1

    results = []

    for path in files:
        result = profile_file(path)

        if result:
            results.append(result)

    successful = [
        r for r in results
        if r["status"] == "PROFILED"
    ]

    report = {
        "project": "RetailX",
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "total_files": len(results),
        "successful_files": len(successful),
        "failed_files": len(results) - len(successful),
        "total_profiled_rows": sum(
            r["total_rows"] for r in successful
        ),
        "total_duplicate_rows": sum(
            r["duplicate_rows"] for r in successful
        ),
        "files": results
    }

    output = REPORT_DIR / "data_quality_report.json"

    with output.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4, default=str)

    print("\n" + "=" * 55)
    print("PROFILING SUMMARY")
    print("=" * 55)
    print(f"Files discovered: {report['total_files']}")
    print(f"Successful: {report['successful_files']}")
    print(f"Failed: {report['failed_files']}")
    print(f"Rows profiled: {report['total_profiled_rows']}")
    print(f"Duplicates: {report['total_duplicate_rows']}")
    print(f"Report saved: {output}")

    return 1 if report["failed_files"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
