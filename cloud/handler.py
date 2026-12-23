"""API Gateway HTTP API payload v2. Read-only, no Oracle or ETL dependencies."""
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs

from .contract import FIELDS, LATEST, MAX_BYTES, digest, encode, object_key, validate, validate_manifest

_s3 = None
_cache = None


def storage():
    global _s3
    if _s3 is None:
        import boto3
        from botocore.config import Config
        _s3 = boto3.client("s3", config=Config(
            connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 2, "mode": "standard"}
        ))
    return _s3


def read(bucket, key, size):
    stream = storage().get_object(Bucket=bucket, Key=key)["Body"]
    try:
        raw = stream.read(size+1)
    finally:
        stream.close()
    if len(raw)>size:
        raise ValueError("Object exceeds limit")
    return raw


def snapshot():
    global _cache
    bucket = os.environ["RETAILX_S3_BUCKET"]
    now = time.monotonic()
    if _cache and _cache[0] == bucket and now < _cache[1]:
        return _cache[2:]
    manifest = json.loads(read(bucket, LATEST, 2048))
    stamp = validate_manifest(manifest)
    if _cache and _cache[0] == bucket and manifest == _cache[2]:
        data = _cache[4]
    else:
        raw = read(bucket,object_key(manifest["version"]),MAX_BYTES)
        if digest(raw) != manifest["sha256"]:
            raise ValueError("Invalid snapshot")
        data = json.loads(raw)
        validate(data)
    ttl = min(300,max(0,int(os.getenv("CACHE_SECONDS","60"))))
    _cache = bucket, now+ttl, manifest, stamp, data
    return manifest, stamp, data


def response(status, body, **headers):
    return {"statusCode":status,"headers":{
        "content-type":"application/json", "cache-control":"no-store",
        "x-content-type-options":"nosniff", **headers
    }, "body":encode(body).decode()}


def route(event):
    method = event["requestContext"]["http"]["method"]
    if method != "GET":
        return response(405, {"detail":"Method not allowed"}, allow="GET")
    path = event["rawPath"]
    if not isinstance(path,str) or not path.startswith("/api/"):
        return response(404, {"detail":"Not found"})
    name = path[5:]
    if name not in FIELDS and name != "health":
        return response(404, {"detail":"Not found"})
    limit = 10
    if name == "products/top":
        query = event.get("rawQueryString")
        if query is None:
            values = [(event.get("queryStringParameters") or {}).get("limit","10")]
        else:
            values = parse_qs(query, keep_blank_values=True, max_num_fields=20).get("limit",["10"])
        value = values[-1]
        if not isinstance(value,str) or not value.isascii() or not value.isdecimal() or len(value)>10 or not 1<=int(value)<=100:
            return response(422, {"detail":[{"loc":["query","limit"],"msg":"Expected an integer from 1 to 100","type":"value_error"}]})
        limit = int(value)
    try:
        manifest, stamp, data = snapshot()
        now = datetime.now(timezone.utc)
        stale = (now-stamp).total_seconds() > int(os.getenv("STALE_SECONDS","86400"))
        headers = {"x-retailx-published-at":manifest["published_at"],"x-retailx-stale":str(stale).lower(),
                   "x-retailx-version":manifest["version"]}
        if name=="health":
            result = {"status":"stale" if stale else "healthy", "database":"S3", "database_connected":True,
                      "timestamp":now.isoformat(),"published_at":manifest["published_at"],
                      "version":manifest["version"],"stale":stale}
        else:
            result = data[name][:limit] if name=="products/top" else data[name]
        return response(200, result, **headers)
    except Exception as exc:
        print(json.dumps({"event":"dataset_error","category":type(exc).__name__}))
        return response(503, {"detail":"Analytics dataset unavailable"})


def lambda_handler(event, context):
    start = time.monotonic()
    try:
        result = route(event)
    except (KeyError,ValueError,TypeError,AttributeError):
        result = response(400, {"detail":"Invalid request"})
    print(json.dumps({"event":"dashboard_request","request_id":getattr(context,"aws_request_id",None),
                      "status":result["statusCode"],"elapsed_ms":round((time.monotonic()-start)*1000)}))
    return result
