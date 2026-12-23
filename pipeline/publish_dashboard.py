"""Final export step. Read Oracle in one consistent snapshot. Dry run unless --publish."""
import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from cloud.contract import FIELDS, LATEST, SCHEMA, digest, encode, object_key, validate, validate_manifest

VIEWS = {
    "dashboard/kpis": "vw_dashboard_kpis",
    "sales/daily": "vw_daily_sales ORDER BY sales_date",
    "sales/monthly": "vw_monthly_sales ORDER BY sales_month",
    "stores/performance": "vw_store_performance ORDER BY revenue DESC",
    "channels/performance": "vw_channel_performance ORDER BY revenue DESC",
    "payments/performance": "vw_payment_performance ORDER BY transactions DESC",
    "activity/summary": "vw_activity_summary ORDER BY total_events DESC",
    "activity/daily": "vw_daily_activity ORDER BY activity_date, event_type",
}
QUERIES = {k: "SELECT " + ", ".join(FIELDS[k].split()) + " FROM " + view for k, view in VIEWS.items()}
QUERIES.update({
    "products/top": """
        SELECT product_id, transactions, units_sold, revenue, revenue_rank,
               ROW_NUMBER() OVER (ORDER BY revenue DESC, product_id) AS row_num
        FROM vw_product_performance ORDER BY row_num FETCH FIRST 100 ROWS ONLY""",
    "customers/segments": """
        SELECT customer_segment, COUNT(*) AS customers, SUM(monetary) AS revenue,
               ROUND(AVG(frequency), 2) AS avg_frequency
        FROM vw_customer_rfm GROUP BY customer_segment ORDER BY revenue DESC""",
    "warehouse/status": """
        SELECT 'Sales' AS dataset, COUNT(*) AS records FROM fact_sales UNION ALL
        SELECT 'Customer Activity', COUNT(*) FROM fact_customer_activity""",
})


def number(x):
    return Decimal(str(x))


def reconcile(data, facts):
    validate(data)
    k = data["dashboard/kpis"]
    sales, unique, units, gross, net, discounts, events, distinct_events, anonymous = map(number, facts)
    def total(path, field):
        return sum(number(row[field]) for row in data[path])
    def require(ok, field):
        if not ok:
            raise ValueError("Reconciliation failed for " + field)
    require(sales == unique and events == distinct_events, "duplicate keys")
    require({r["dataset"]:r["records"] for r in data["warehouse/status"]} ==
            {"Sales":sales, "Customer Activity":events}, "warehouse")
    require((k["total_transactions"], k["total_units_sold"], number(k["net_revenue"]),
             number(k["gross_revenue"]), number(k["total_discount"])) ==
            (sales, units, net, gross, discounts), "KPIs")
    require(gross-net == discounts, "discounts")
    for path in ("sales/daily","sales/monthly","stores/performance","channels/performance","payments/performance"):
        require(total(path, "transactions")==sales and
                total(path, "net_revenue" if path=="sales/daily" else "revenue")==net, path)
    for path in ("sales/daily","stores/performance"):
        require(total(path, "units_sold")==units, path)
    require(total("sales/daily","gross_revenue")==gross, "gross")
    require(total("customers/segments","customers")==k["unique_customers"] and
            total("customers/segments","revenue")+anonymous==net,"segments")
    for path in ("activity/daily","activity/summary"):
        require(total(path,"total_events")==events,path)
    products = data["products/top"]
    require([p["row_num"] for p in products]==list(range(1,len(products)+1)) and
            len({p["product_id"] for p in products})==len(products), "products")
    require(data["sales/monthly"][0]["growth_pct"] is None, "initial growth")
    return encode(data)


def extract():
    from config.database import get_connection
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        data = {}
        for name, query in QUERIES.items():
            cur.execute(query)
            keys = [c[0].lower() for c in cur.description]
            rows = [dict(zip(keys, (v.isoformat() if isinstance(v,datetime) else v for v in row)))
                    for row in cur.fetchall()]
            data[name] = rows[0] if name=="dashboard/kpis" and len(rows)==1 else rows
        cur.execute("""
            SELECT s.n, s.ids, s.units, s.gross, s.net, s.discounts, a.n, a.ids, s.anonymous
            FROM (SELECT COUNT(*) n, COUNT(DISTINCT transaction_id) ids, SUM(quantity) units,
                         SUM(gross_amount) gross, SUM(net_amount) net, SUM(discount_amount) discounts,
                         SUM(CASE WHEN customer_key=0 THEN net_amount ELSE 0 END) anonymous
                  FROM fact_sales) s
            CROSS JOIN (SELECT COUNT(*) n, COUNT(DISTINCT event_id) ids FROM fact_customer_activity) a
        """)
        return data, cur.fetchone()


def read_object(s3, bucket, key):
    obj = s3.get_object(Bucket=bucket, Key=key)
    try:
        return obj["Body"].read(), obj["ETag"]
    finally:
        obj["Body"].close()


def publish(s3, bucket, source=extract):
    # Capture the pointer before extraction so an overlapping run cannot replace a newer commit.
    existing = s3.list_objects_v2(Bucket=bucket,Prefix=LATEST,MaxKeys=1).get("Contents",[])
    if existing and existing[0]["Key"] == LATEST:
        old, etag = read_object(s3,bucket,LATEST)
        validate_manifest(json.loads(old))
        condition = {"IfMatch":etag}
    else:
        condition = {"IfNoneMatch":"*"}
    data, facts = source()
    blob = reconcile(data, facts)
    now = datetime.now(timezone.utc)
    version = now.strftime("%Y%m%dT%H%M%S%fZ-") + uuid.uuid4().hex[:12]
    key = object_key(version)
    put = {"Bucket":bucket,"ContentType":"application/json","ServerSideEncryption":"AES256"}
    s3.put_object(**put, Key=key, Body=blob, IfNoneMatch="*")
    saved, _ = read_object(s3,bucket,key)
    if saved != blob:
        raise ValueError("Read-back verification failed")
    meta = {"schema":SCHEMA,"version":version,"published_at":now.isoformat(),"sha256":digest(blob)}
    validate_manifest(meta)
    s3.put_object(**put, Key=LATEST, Body=encode(meta), **condition)
    return meta


def verified_bucket():
    # Existing ETL reports are local-only. Never include the name in a browser response.
    bucket = os.getenv("RETAILX_S3_BUCKET")
    if not bucket:
        reports = Path(__file__).resolve().parents[1]/"reports"
        cloud = json.loads((reports/"cloud_export_report.json").read_text(encoding="utf-8-sig"))
        athena = json.loads((reports/"athena_report.json").read_text(encoding="utf-8-sig"))
        bucket = cloud["bucket"]
        if not bucket or bucket != athena["bucket"]:
            raise ValueError("Configure RETAILX_S3_BUCKET")
    return bucket


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--check-storage", action="store_true")
    args = parser.parse_args()
    if args.publish or args.check_storage:
        import boto3
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[1]/".env")
        session = boto3.Session(region_name=os.getenv("AWS_REGION","ap-south-1"))
        account = session.client("sts").get_caller_identity()["Account"]
        s3 = session.client("s3")
        bucket = verified_bucket()
        args_s3 = {"Bucket":bucket,"ExpectedBucketOwner":account}
        region = s3.get_bucket_location(**args_s3)["LocationConstraint"] or "us-east-1"
        if region != session.region_name:
            raise RuntimeError("Bucket region mismatch")
        block = s3.get_public_access_block(**args_s3)["PublicAccessBlockConfiguration"]
        if len(block)!=4 or not all(block.values()):
            raise RuntimeError("Bucket public access safeguards are incomplete")
        print("Verified private storage in", region)
        if args.publish:
            print("Published", publish(s3,bucket)["version"])
            return
    data, facts = extract()
    print("Dry run reconciled",len(data),"aggregates,",len(reconcile(data,facts)),"bytes. No upload.")


if __name__ == "__main__":
    main()
