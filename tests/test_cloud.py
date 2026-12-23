import io
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from cloud import handler
from cloud.contract import FIELDS, LATEST, encode
from pipeline.publish_dashboard import publish
from scripts.build_lambda import build


class MemoryStore:
    class NoSuchKey(Exception):
        pass

    def __init__(self):
        self.objects = {}
        self.exceptions = SimpleNamespace(NoSuchKey=self.NoSuchKey)
        self.reads = 0

    def put_object(self, Key, Body, **options):
        if Key in self.objects:
            assert options["IfMatch"] == self.objects[Key][1]
        else:
            assert options["IfNoneMatch"] == "*"
        self.objects[Key] = (Body, str(len(self.objects)))

    def get_object(self, Key, **options):
        self.reads += 1
        if Key not in self.objects:
            raise self.NoSuchKey()
        body, etag = self.objects[Key]
        return {"Body":io.BytesIO(body),"ETag":etag}

    def list_objects_v2(self, Prefix, **options):
        return {"Contents":[{"Key":key} for key in self.objects if key.startswith(Prefix)]}


def request(path="health", query="", method="GET"):
    return handler.lambda_handler({"rawPath":"/api/"+path, "requestContext":{"http":{"method":method}},
                                   "rawQueryString":query},None)


@pytest.fixture
def store(monkeypatch):
    s3 = MemoryStore()
    monkeypatch.setenv("RETAILX_S3_BUCKET","fixture")
    monkeypatch.setenv("STALE_SECONDS","86400")
    monkeypatch.setattr(handler,"_cache",None)
    monkeypatch.setattr(handler,"_s3",s3)
    return s3


def fixture_data():
    # Synthetic rows are confined to these isolated unit tests.
    data = {path:[{k:1 for k in fields.split()}] for path,fields in FIELDS.items()}
    data["dashboard/kpis"] = dict(data["dashboard/kpis"][0],gross_revenue=2)
    data["sales/daily"][0].update(gross_revenue=2,sales_date="2026-01-01")
    data["sales/monthly"][0].update(sales_month="2026-01-01",previous_revenue=None,growth_pct=None)
    data["warehouse/status"] = [{"dataset":x,"records":1} for x in ["Sales","Customer Activity"]]
    for path, key in [("products/top","product_id"),("stores/performance","store_id"),
                      ("channels/performance","channel_name"),("payments/performance","payment_method"),
                      ("customers/segments","customer_segment"),("activity/summary","event_type"),
                      ("activity/daily","event_type")]:
        data[path][0][key] = "test"
    data["activity/daily"][0]["activity_date"]="2026-01-01"
    return data, (1,1,1,2,1,1,1,1,0)


def test_cache_and_contract(store):
    meta = publish(store,"fixture",fixture_data)
    store.reads=0
    for path in ["health",*FIELDS]:
        response = request(path)
        assert response["statusCode"] == 200
        assert response["headers"]["x-retailx-version"] == meta["version"]
        assert response["headers"]["x-retailx-stale"] == "false"
    assert store.reads == 2


def test_failed_publication_preserves_pointer(store, monkeypatch):
    publish(store,"fixture",fixture_data)
    previous = store.objects[LATEST]
    data,facts = fixture_data()
    data["dashboard/kpis"]["net_revenue"] += 1
    with pytest.raises(ValueError):
        publish(store,"fixture",lambda:(data,facts))
    data,facts = fixture_data()
    data["products/top"][0]["customer_id"] = "forbidden"
    with pytest.raises(ValueError):
        publish(store,"fixture",lambda:(data,facts))
    original = store.put_object
    def corrupt(Key,Body,**kw):
        original(Key,Body+b"!",**kw)
    monkeypatch.setattr(store,"put_object",corrupt)
    with pytest.raises(ValueError,match="Read-back"):
        publish(store,"fixture",fixture_data)
    assert store.objects[LATEST] == previous


def test_concurrent_write_is_rejected(store):
    publish(store,"fixture",fixture_data)
    def overlapping():
        publish(store,"fixture",fixture_data)
        return fixture_data()
    with pytest.raises(AssertionError):
        publish(store,"fixture",overlapping)


def test_stale_and_corrupt(store,monkeypatch):
    meta = publish(store,"fixture",fixture_data)
    meta["published_at"] = (datetime.now(timezone.utc)-timedelta(days=3)).isoformat()
    store.objects[LATEST]=(encode(meta),"tag")
    assert json.loads(request()["body"])["stale"] is True
    monkeypatch.setattr(handler,"_cache",None)
    meta["sha256"]="0"*64
    store.objects[LATEST]=(encode(meta),"tag")
    assert request()["statusCode"] == 503
    store.objects[LATEST]=(b"malformed","tag")
    assert request()["statusCode"] == 503


@pytest.mark.parametrize("failure",[TimeoutError,PermissionError,MemoryStore.NoSuchKey])
def test_storage_errors(store, failure, monkeypatch):
    def unavailable(**kwargs):
        raise failure("internal error")
    monkeypatch.setattr(store,"get_object",unavailable)
    result=request()
    assert result["statusCode"]==503
    assert "internal" not in result["body"]


def test_invalid_requests(store):
    assert handler.lambda_handler({},None)["statusCode"]==400
    assert request("unknown")["statusCode"]==404
    assert request(method="POST")["statusCode"]==405
    for limit in ["","bad","0","-1","101","1.5"]:
        assert request("products/top","limit="+limit)["statusCode"]==422
    assert store.reads==0


def test_archive_is_repeatable(tmp_path):
    assert build(tmp_path/"one.zip")==build(tmp_path/"two.zip")
