import json

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import ingest
from app.db import Base
from app.models import DataSource, Indicator, RowChange, Snapshot


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    store = {}
    monkeypatch.setattr(ingest, "put_raw", lambda key, body: store.__setitem__(key, body))
    monkeypatch.setattr(ingest, "get_raw", lambda key: store[key])
    with Session() as session:
        yield session
    engine.dispose()


def make_source(db):
    source = DataSource(name="Test dataset", url="https://example.org/data.csv", format="csv", primary_key="id")
    db.add(source)
    db.flush()
    db.add(Indicator(source_id=source.id, name="Total", operation="sum", field_name="amount"))
    db.commit()
    return source


def test_csv_parser_rejects_missing_and_duplicate_primary_keys():
    with pytest.raises(ValueError, match="missing"):
        ingest.parse_rows(b"name\nA\n", "csv", "id")
    with pytest.raises(ValueError, match="appears more than once"):
        ingest.parse_rows(b"id,amount\n1,2\n1,3\n", "csv", "id")


def test_json_data_envelope_and_numeric_indicators():
    fields, rows = ingest.parse_rows(json.dumps({"data": [{"id": "a", "amount": 1}, {"id": "b", "amount": 2}]}).encode(), "json", "id")
    assert fields == ["id", "amount"]
    assert ingest.indicator_values(rows, [Indicator(name="Total", operation="sum", field_name="amount")]) == {"Total": 3.0}


def test_snapshot_diff_tracks_added_removed_updated_and_indicator_impact(db):
    source = make_source(db)
    first = b"id,amount,label\n1,10,old\n2,5,stay\n"
    second = b"id,amount,label\n1,14,new\n3,8,added\n"
    assert ingest.create_snapshot(db, source, first)["status"] == "baseline"
    result = ingest.create_snapshot(db, source, second)
    assert result["status"] == "changed"
    assert result["summary"] == {
        "added_rows": 1,
        "removed_rows": 1,
        "changed_rows": 1,
        "changed_cells": 2,
        "schema_added": [],
        "schema_removed": [],
        "indicator_deltas": {"Total": 7.0},
    }
    changes = list(db.scalars(select(RowChange).where(RowChange.snapshot_id == result["snapshot_id"])))
    assert {change.change_type for change in changes} == {"added", "removed", "updated"}
    assert db.scalar(select(Snapshot).where(Snapshot.id == result["snapshot_id"])).row_count == 2


def test_identical_source_bytes_are_deduplicated(db):
    source = make_source(db)
    raw = b"id,amount\n1,10\n"
    first = ingest.create_snapshot(db, source, raw)
    second = ingest.create_snapshot(db, source, raw)
    assert second["status"] == "unchanged"
    assert second["snapshot_id"] == first["snapshot_id"]
    assert db.scalar(select(Snapshot.id).where(Snapshot.source_id == source.id)) == first["snapshot_id"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/data.csv", "http://localhost/data.csv", "file:///etc/passwd"])
def test_private_or_non_http_source_is_rejected(url):
    with pytest.raises(Exception):
        ingest.validate_public_url(url)
