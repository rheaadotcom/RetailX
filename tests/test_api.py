"""Unit checks use no live database or warehouse writes."""
import pytest
from pathlib import Path
from dotenv import dotenv_values
from fastapi import HTTPException

from backend import main


def test_environment_template_contains_no_credentials():
    values = dotenv_values(Path(__file__).resolve().parents[1] / ".env.example")
    sensitive = ("PASSWORD", "SECRET", "TOKEN", "ACCESS_KEY")
    assert not any(value for key, value in values.items() if any(k in key for k in sensitive))


def test_connection_failure_is_sanitized(monkeypatch):
    def unavailable():
        raise RuntimeError("internal database detail")

    monkeypatch.setattr(main, "get_connection", unavailable)
    with pytest.raises(HTTPException) as result:
        main.health()
    assert result.value.status_code == 503
    assert result.value.detail == "Warehouse query failed"


def test_product_limit_is_bound(monkeypatch):
    def fetch(query, params):
        assert "row_num <= :limit" in query
        assert params == {"limit": 17}
        return []

    monkeypatch.setattr(main, "fetch_data", fetch)
    assert main.top_products(17) == []
