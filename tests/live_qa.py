"""Opt-in read-only verification. Run python -m tests.live_qa with the local API running."""
from datetime import datetime
from decimal import Decimal
from json import loads
from statistics import median
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from config.database import get_connection

ORIGIN = "http://127.0.0.1:8000/api/"
# Plain fields are numbers, $ denotes text and ? denotes a nullable number.
SCHEMAS = {
    "health": "$status $database !database_connected $timestamp",
    "dashboard/kpis": "total_transactions total_units_sold gross_revenue net_revenue total_discount avg_transaction_value unique_customers",
    "sales/daily": "$sales_date transactions units_sold gross_revenue net_revenue",
    "sales/monthly": "$sales_month transactions revenue ?previous_revenue ?growth_pct",
    "products/top?limit=100": "$product_id transactions units_sold revenue revenue_rank row_num",
    "stores/performance": "$store_id transactions units_sold revenue store_rank",
    "channels/performance": "$channel_name transactions revenue revenue_share_pct",
    "payments/performance": "$payment_method transactions revenue transaction_share_pct",
    "customers/segments": "$customer_segment customers revenue avg_frequency",
    "activity/summary": "$event_type total_events unique_customers",
    "activity/daily": "$activity_date $event_type total_events",
    "warehouse/status": "$dataset records",
}


def get(path):
    with urlopen(ORIGIN + path, timeout=45) as r:
        assert r.status == 200 and r.headers.get_content_type() == "application/json"
        return loads(r.read(), parse_float=Decimal)


def verify_api():
    results = {}
    for path, columns in SCHEMAS.items():
        timings = []
        for _ in range(3):
            start = perf_counter()
            data = get(path)
            timings.append(round((perf_counter() - start) * 1000))
            rows = [data] if path in ("health", "dashboard/kpis") else data
            assert isinstance(rows, list) and rows
            for row in rows:
                assert set(row) == {k.lstrip("$!?") for k in columns.split()}, path
                for k in columns.split():
                    key = k.lstrip("$!?")
                    v = row[key]
                    if k.startswith("?") and v is None:
                        continue
                    if k.startswith("$"):
                        assert isinstance(v, str) and v.strip()
                        if key.endswith(("_date", "_month")) or key == "timestamp":
                            datetime.fromisoformat(v)
                    elif k.startswith("!"):
                        assert v is True
                    else:
                        assert type(v) in (int, Decimal) and Decimal(v).is_finite(), key
        results[path] = data
        print(path, "rows", len(rows), "median ms", median(timings), timings, flush=True)
    assert results["health"]["status"] == "healthy"
    assert len(get("products/top")) == 10
    assert len(get("products/top?limit=1")) == 1
    for limit in ("0", "101", "invalid"):
        try:
            get("products/top?limit=" + limit)
        except HTTPError as e:
            assert e.code == 422
        else:
            raise AssertionError("Invalid product limit accepted")
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173", "https://untrusted.invalid"):
        with urlopen(Request(ORIGIN + "health", headers={"Origin": origin}), timeout=20) as r:
            assert r.headers.get("Access-Control-Allow-Origin") == (origin if origin.startswith("http:") else None)
            assert not r.headers.get("Access-Control-Allow-Credentials")
    print("Schemas, limits and CORS passed")
    return results


def reconcile(data):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("""
            SELECT COUNT(*), COUNT(DISTINCT transaction_id), SUM(quantity),
                   SUM(gross_amount), SUM(net_amount), SUM(discount_amount),
                   SUM(CASE WHEN gross_amount - net_amount = discount_amount THEN 0 ELSE 1 END),
                   SUM(CASE WHEN ABS(ROUND(quantity * unit_price * (1-discount_pct),2) - net_amount) > .01 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN customer_key = 0 THEN net_amount ELSE 0 END)
            FROM fact_sales
        """)
        n, ids, units, gross, net, discount, bad, invalid, unknown = cur.fetchone()
        print("Sales, unique, units, gross, net, discount, mismatches, invalid net, unassigned revenue",
              n, ids, units, gross, net, discount, bad, invalid, unknown)
        assert n == ids and not bad and not invalid
        cur.execute("SELECT COUNT(*), COUNT(DISTINCT event_id) FROM fact_customer_activity")
        events, unique = cur.fetchone()
        assert events == unique
        print("Activity, unique, Gold", events, unique, n+events)
        assert {r["dataset"]: r["records"] for r in data["warehouse/status"]} == {"Sales": n, "Customer Activity": events}
        k = data["dashboard/kpis"]
        assert (n, units, Decimal(str(gross)), Decimal(str(net)), Decimal(str(discount))) == (
            k["total_transactions"], k["total_units_sold"], k["gross_revenue"], k["net_revenue"], k["total_discount"])
        assert k["gross_revenue"] - k["net_revenue"] == k["total_discount"]
        cur.execute("""
            SELECT TO_CHAR(transaction_ts, 'YYYY-MM-DD'), COUNT(*), SUM(quantity), SUM(gross_amount), SUM(net_amount)
            FROM fact_sales GROUP BY TO_CHAR(transaction_ts, 'YYYY-MM-DD') ORDER BY 1
        """)
        sales = cur.fetchall()
        assert [(day, count, qty, Decimal(str(g)), Decimal(str(v))) for day, count, qty, g, v in sales] == [
            (r["sales_date"][:10], r["transactions"], r["units_sold"], r["gross_revenue"], r["net_revenue"])
            for r in data["sales/daily"]]
        cur.execute("""
            SELECT TO_CHAR(event_timestamp, 'YYYY-MM-DD'), event_type, COUNT(*) FROM fact_customer_activity
            GROUP BY TO_CHAR(event_timestamp, 'YYYY-MM-DD'), event_type ORDER BY 1, 2
        """)
        daily = cur.fetchall()
        assert daily == [(r["activity_date"][:10], r["event_type"], r["total_events"]) for r in data["activity/daily"]]
        print("Sales and events", sales[0][0], sales[-1][0], daily[0][0], daily[-1][0])
        cur.execute("""
            SELECT p.product_id, SUM(f.net_amount), SUM(f.quantity), COUNT(*) FROM fact_sales f
            JOIN dim_product p ON f.product_key = p.product_key
            GROUP BY p.product_id ORDER BY 2 DESC, 1 FETCH FIRST 100 ROWS ONLY
        """)
        assert [(p, Decimal(str(v)), u, t) for p,v,u,t in cur.fetchall()] == [
            (r["product_id"],r["revenue"],r["units_sold"],r["transactions"]) for r in data["products/top?limit=100"]]
        for report in ("stores/performance", "channels/performance", "payments/performance", "sales/monthly"):
            assert sum(r["transactions"] for r in data[report]) == n
            assert sum(r["revenue"] for r in data[report]) == k["net_revenue"]
        assert sum(r["units_sold"] for r in data["stores/performance"]) == units
        assert sum(r["customers"] for r in data["customers/segments"]) == k["unique_customers"]
        assert sum(r["revenue"] for r in data["customers/segments"]) + Decimal(str(unknown)) == k["net_revenue"]
        assert sum(r["total_events"] for r in data["activity/summary"]) == events
        first = data["sales/monthly"][0]
        assert first["growth_pct"] is None and first["previous_revenue"] is None
        print("Reconciliation passed")


if __name__ == "__main__":
    reconcile(verify_api())
