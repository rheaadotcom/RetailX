"""Only these aggregate columns can enter a published dataset or HTTP response."""
import hashlib
import json
import math
import re
from datetime import datetime, timezone

SCHEMA = 1
PREFIX = "dashboard"
LATEST = PREFIX + "/latest.json"
MAX_BYTES = 4_000_000
VERSION = re.compile(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{12}")
FIELDS = {
    "dashboard/kpis": "total_transactions total_units_sold gross_revenue net_revenue total_discount avg_transaction_value unique_customers",
    "sales/daily": "sales_date transactions units_sold gross_revenue net_revenue",
    "sales/monthly": "sales_month transactions revenue previous_revenue growth_pct",
    "products/top": "product_id transactions units_sold revenue revenue_rank row_num",
    "stores/performance": "store_id transactions units_sold revenue store_rank",
    "channels/performance": "channel_name transactions revenue revenue_share_pct",
    "payments/performance": "payment_method transactions revenue transaction_share_pct",
    "customers/segments": "customer_segment customers revenue avg_frequency",
    "activity/summary": "event_type total_events unique_customers",
    "activity/daily": "activity_date event_type total_events",
    "warehouse/status": "dataset records",
}
LABELS = {"product_id","store_id","channel_name","payment_method","customer_segment","event_type","dataset"}
DATES = {"sales_date","sales_month","activity_date"}


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def object_key(version):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Invalid publication version")
    return f"{PREFIX}/versions/{version}.json"


def validate_manifest(meta):
    if set(meta) != {"schema", "version", "published_at", "sha256"} or meta["schema"] != SCHEMA:
        raise ValueError("Unexpected manifest")
    object_key(meta["version"])
    if not re.fullmatch("[a-f0-9]{64}", meta["sha256"]):
        raise ValueError("Invalid checksum")
    stamp = datetime.fromisoformat(meta["published_at"])
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid publication date")
    return stamp


def validate(data):
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise ValueError("Missing or unexpected datasets")
    for path, columns in FIELDS.items():
        rows = [data[path]] if path == "dashboard/kpis" else data[path]
        if not isinstance(rows, list) or not rows or (path == "products/top" and len(rows) > 100):
            raise ValueError("Missing or oversized result")
        expected = set(columns.split())
        for row in rows:
            if not isinstance(row, dict) or set(row) != expected:
                raise ValueError("Unexpected columns")
            for key, value in row.items():
                if key in LABELS:
                    if not isinstance(value,str) or not value.strip() or len(value)>128:
                        raise ValueError("Invalid aggregate label")
                elif key in DATES:
                    datetime.fromisoformat(value)
                elif key in {"growth_pct","previous_revenue"} and value is None:
                    continue
                elif type(value) not in (int,float) or not math.isfinite(value):
                    raise ValueError("Invalid numeric value")
    if len(encode(data)) > MAX_BYTES:
        raise ValueError("Snapshot exceeds safe size")
