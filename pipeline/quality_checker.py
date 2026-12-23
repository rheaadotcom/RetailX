
import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"

REPORTS.mkdir(parents=True, exist_ok=True)

issues = []


def load_master(filename, key):
    paths = list(RAW.rglob(filename))

    if len(paths) != 1:
        raise ValueError(
            f"Expected one {filename}, found {len(paths)}"
        )

    df = pd.read_csv(paths[0], dtype="string")
    return set(df[key].dropna().str.strip())


def check_filename(filename):
    if not re.fullmatch(
        r"sales_\d{4}-\d{2}-\d{2}\.csv", filename
    ):
        return False

    try:
        datetime.strptime(
            filename, "sales_%Y-%m-%d.csv"
        )
        return True
    except ValueError:
        return False


def record_issue(df, mask, code, description, impact):
    mask = mask.fillna(False)
    count = int(mask.sum())

    examples = df.loc[
        mask,
        ["source_file", "source_row", "transaction_id"]
    ].head(5).to_dict("records")

    issues.append({
        "rule": code,
        "description": description,
        "impact": impact,
        "affected_rows": count,
        "examples": examples
    })

    print(f"{code} | {description}: {count}")


def main():

    print("=" * 60)
    print("RETAILX - ADVANCED DATA QUALITY CHECKER")
    print("=" * 60)

    issues.clear()

    files = sorted(RAW.rglob("sales*.csv"))

    if not files:
        raise FileNotFoundError("No sales CSV files found")

    required = {
        "transaction_id", "transaction_ts",
        "store_id", "product_id", "customer_id",
        "quantity", "unit_price", "discount_pct",
        "payment_method", "channel",
        "gross_amount", "net_amount"
    }

    frames = []
    schema_errors = []

    for path in files:

        df = pd.read_csv(path, dtype="string")

        missing = required - set(df.columns)
        extra = set(df.columns) - required

        if missing or extra:
            schema_errors.append({
                "file": str(path.relative_to(RAW)),
                "rows": len(df),
                "missing_columns": sorted(missing),
                "extra_columns": sorted(extra)
            })

            print(f"[SCHEMA WARNING] {path.name}")

        df["source_file"] = str(path.relative_to(RAW))
        df["source_row"] = range(1, len(df) + 1)
        df["valid_filename"] = check_filename(path.name)
        df["valid_schema"] = not (missing or extra)

        for column in missing:
            df[column] = pd.NA

        frames.append(df)

    sales = pd.concat(frames, ignore_index=True)

    quantity = pd.to_numeric(
        sales["quantity"], errors="coerce"
    )

    price = pd.to_numeric(
        sales["unit_price"], errors="coerce"
    )

    discount = pd.to_numeric(
        sales["discount_pct"], errors="coerce"
    )

    gross = pd.to_numeric(
        sales["gross_amount"], errors="coerce"
    )

    net = pd.to_numeric(
        sales["net_amount"], errors="coerce"
    )

    expected_gross = quantity * price
    expected_net = expected_gross * (1 - discount)

    ids = sales["transaction_id"].str.strip()
    missing_id = ids.isna() | ids.eq("")

    dates = pd.to_datetime(
        sales["transaction_ts"],
        errors="coerce",
        format="mixed"
    )

    stores = load_master("stores.csv", "store_id")
    products = load_master("products.csv", "product_id")
    customers = load_master("customers.csv", "customer_id")

    # DQ01 - Duplicate transaction IDs
    record_issue(
        sales,
        ids.duplicated(keep="first") & ~missing_id,
        "DQ01", "Duplicate transaction ID",
        "Double-counted revenue"
    )

    # DQ02 - Missing transaction IDs
    record_issue(
        sales, missing_id,
        "DQ02", "Missing transaction ID",
        "Missing business key"
    )

    # DQ03 - Invalid transaction timestamps
    record_issue(
        sales, dates.isna(),
        "DQ03", "Invalid timestamp",
        "Incorrect date-based reporting"
    )

    # DQ04 - Invalid quantities
    record_issue(
        sales,
        quantity.isna()
        | ~np.isfinite(quantity)
        | (quantity <= 0)
        | (quantity % 1 != 0),
        "DQ04", "Invalid quantity",
        "Incorrect sales volume"
    )

    # DQ05 - Invalid prices
    record_issue(
        sales,
        price.isna()
        | ~np.isfinite(price)
        | (price < 0),
        "DQ05", "Invalid selling price",
        "Incorrect revenue"
    )

    # DQ06 - Invalid discounts
    record_issue(
        sales,
        discount.isna() | ~discount.between(0, 1),
        "DQ06", "Invalid discount",
        "Incorrect net revenue"
    )

    # DQ07 - Invalid payment methods
    record_issue(
        sales,
        ~sales["payment_method"].isin(
            ["UPI", "Card", "Cash", "NetBanking"]
        ),
        "DQ07", "Invalid payment method",
        "Incorrect payment analysis"
    )

    # DQ08 - Invalid sales channels
    record_issue(
        sales,
        ~sales["channel"].isin(
            ["Store", "Web", "Mobile"]
        ),
        "DQ08", "Invalid sales channel",
        "Incorrect channel analysis"
    )

    # DQ09 - Gross amount mismatch
    record_issue(
        sales,
        gross.isna()
        | expected_gross.isna()
        | ~np.isfinite(gross)
        | ~np.isfinite(expected_gross)
        | ((gross - expected_gross).abs() > 0.01),
        "DQ09", "Gross amount mismatch",
        "Revenue reconciliation failure"
    )

    # DQ10 - Net amount mismatch
    record_issue(
        sales,
        net.isna()
        | expected_net.isna()
        | ~np.isfinite(net)
        | ~np.isfinite(expected_net)
        | ((net - expected_net).abs() > 0.01),
        "DQ10", "Net amount mismatch",
        "Incorrect net revenue"
    )

    # DQ11 - Unknown store IDs
    record_issue(
        sales,
        ~sales["store_id"].str.strip().isin(stores),
        "DQ11", "Unknown store ID",
        "Broken store relationship"
    )

    # DQ12 - Unknown product IDs
    record_issue(
        sales,
        ~sales["product_id"].str.strip().isin(products),
        "DQ12", "Unknown product ID",
        "Broken product relationship"
    )

    customer = sales["customer_id"].str.strip()
    missing_customer = customer.isna() | customer.eq("")

    # DQ13 - Missing customer IDs
    record_issue(
        sales,
        missing_customer,
        "DQ13", "Missing customer ID",
        "Requires unknown-member mapping"
    )

    # DQ14 - Unknown customer IDs
    record_issue(
        sales,
        ~missing_customer & ~customer.isin(customers),
        "DQ14", "Unknown customer ID",
        "Broken customer relationship"
    )

    # DQ15 - Invalid source filename
    record_issue(
        sales,
        ~sales["valid_filename"],
        "DQ15", "Invalid source filename",
        "Unreliable batch date"
    )

    # DQ16 - Schema mismatch
    record_issue(
        sales,
        ~sales["valid_schema"],
        "DQ16", "Schema mismatch",
        "Unexpected source structure"
    )

    report = {
        "project": "RetailX",
        "generated_at": datetime.now().isoformat(),
        "total_sales_rows": len(sales),
        "sales_files": len(files),
        "rules_checked": len(issues),
        "issue_types_detected": sum(
            item["affected_rows"] > 0
            for item in issues
        ),
        "schema_errors": schema_errors,
        "issues": issues
    }

    output = REPORTS / "advanced_quality_report.json"

    output.write_text(
        json.dumps(report, indent=4, default=str),
        encoding="utf-8"
    )

    print("\n" + "=" * 60)
    print("DATA QUALITY SUMMARY")
    print("=" * 60)

    print("Sales files:", len(files))
    print("Total sales rows:", len(sales))
    print("Rules checked:", len(issues))
    print("Issue types detected:",
          report["issue_types_detected"])
    print("Report saved:", output)


if __name__ == "__main__":
    main()
