import pytest

import sample
from market_goblin import parsers
from market_goblin.errors import LoadError
from market_goblin.loader import read_day


def test_reads_a_day_and_matches_delivery(tmp_path):
    sample.write_day(tmp_path)
    rows, summaries = read_day(tmp_path, sample.DAY)
    got = {(r["exchange"], r["symbol"]): r["delivery_qty"] for r in rows}
    assert got == {("NSE", "AAA"): 60, ("NSE", "BBB"): None,
                   ("BSE", "AAA"): 40, ("BSE", "CCC"): None}
    assert [s["unmatched_delivery"] for s in summaries] == [1, 0]


def test_missing_file_is_named(tmp_path):
    sample.write_day(tmp_path)
    (tmp_path / "SCBSEALL2312.zip").unlink()
    with pytest.raises(LoadError, match="SCBSEALL2312.TXT"):
        read_day(tmp_path, sample.DAY)


def test_wrong_date_is_rejected():
    text = sample.NSE_PRICES.replace("2026-12-23", "2026-12-22")
    with pytest.raises(LoadError, match="expected 2026-12-23"):
        parsers.parse_bhavcopy(text, "NSE", sample.DAY, "file")


def test_missing_column_is_named():
    text = sample.NSE_PRICES.replace("ClsPric", "Close")
    with pytest.raises(LoadError, match="ClsPric"):
        parsers.parse_bhavcopy(text, "NSE", sample.DAY, "file")


def test_cut_off_delivery_file_is_rejected():
    text = sample.NSE_DELIVERY.replace("20,2,ZZZ,EQ,10,10,100.00\n", "")
    with pytest.raises(LoadError, match="incomplete"):
        parsers.parse_nse_delivery(text, sample.DAY, "file")
