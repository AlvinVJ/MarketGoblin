import pytest

import sample
from market_goblin import db
from market_goblin.errors import LoadError
from market_goblin.loader import load_day

pytest.importorskip("duckdb")


def counts(con):
    return con.execute("SELECT COUNT(*), COUNT(delivery_qty) FROM daily_prices").fetchone()


def test_reload_replaces_the_day(tmp_path):
    sample.write_day(tmp_path)
    con = db.connect(tmp_path / "db" / "test.duckdb")
    load_day(con, tmp_path, sample.DAY)
    load_day(con, tmp_path, sample.DAY)
    assert counts(con) == (4, 2)


def test_failed_load_keeps_existing_data(tmp_path):
    sample.write_day(tmp_path)
    con = db.connect(tmp_path / "test.duckdb")
    load_day(con, tmp_path, sample.DAY)
    (tmp_path / "SCBSEALL2312.zip").unlink()
    with pytest.raises(LoadError):
        load_day(con, tmp_path, sample.DAY)
    assert counts(con) == (4, 2)


def test_failure_while_writing_is_rolled_back(tmp_path, monkeypatch):
    sample.write_day(tmp_path)
    con = db.connect(tmp_path / "test.duckdb")
    load_day(con, tmp_path, sample.DAY)
    insert = db.insert_prices

    def fail_after_writing(con, rows):
        insert(con, rows[:1])
        raise RuntimeError("disk full")

    monkeypatch.setattr(db, "insert_prices", fail_after_writing)
    with pytest.raises(RuntimeError):
        load_day(con, tmp_path, sample.DAY)
    assert counts(con) == (4, 2)
