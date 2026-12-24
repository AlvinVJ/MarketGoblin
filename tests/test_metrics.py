"""Classification, restricted stocks, and the daily_metrics table."""

from datetime import date, timedelta

import pytest

from market_goblin import db, formulas, metrics, prepare
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")

START = date(2026, 6, 1)


def isin(number, kind="01"):
    return f"INE{number:04d}{kind}01{number % 10}"


def day(n):
    return START + timedelta(days=n)


class Market:
    def __init__(self, folder):
        self.folder = folder
        self.con = db.connect(folder / "t.duckdb")

    def add(self, n, exchange, code, series, stock, volume=1000, delivered=400, price=100):
        self.con.execute(
            "insert into daily_prices values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [day(n), exchange, code, series, stock, code, code, price, price, price,
             price, price, 100, volume, price * volume, 10, delivered])

    def finish(self):
        prepare.run(self.con, self.folder, self.folder / "none.toml")
        metrics.fill(self.con)


@pytest.fixture
def market(tmp_path):
    return Market(tmp_path)


def get(market, columns, symbol, n):
    return market.con.execute(f"select {columns} from daily_metrics where symbol = ? and day = ?",
                       [symbol, day(n)]).fetchone()


def test_groups_go_by_listing_in_any_series(market):
    for n in range(10):
        market.add(n, "NSE", "BOTH", "EQ", isin(1))
        market.add(n, "BSE", "1", "A", isin(1), 500, 100)
        market.add(n, "NSE", "LONE", "EQ", isin(2))
        market.add(n, "BSE", "3", "X", isin(3))
        market.add(n, "NSE", "SMALL", "SM", isin(4))    # listed on NSE, in a series we skip
        market.add(n, "BSE", "4", "B", isin(4))
        market.add(n, "NSE", "RIGHTS-RE", "BE", isin(5, "20"))
    market.add(10, "NSE", "BOTH", "EQ", isin(1))        # BSE did not trade this day
    market.finish()
    assert get(market, "market, volume, dpct", "BOTH", 9) == (
        "common", 1500, pytest.approx(100 / 3))
    assert get(market, "market, volume", "BOTH", 10) == ("common", 1000)
    assert get(market, "market", "LONE", 9) == ("nse_only",)
    assert get(market, "market", "3", 9) == ("bse_only",)
    assert get(market, "market", "4", 9) == ("common",)
    assert get(market, "market", "RIGHTS-RE", 9) is None


def test_joining_nse_later_does_not_rewrite_or_cut_the_past(market):
    for n in range(10):
        market.add(n, "NSE", "OTHER", "EQ", isin(1))   # trading days come from NSE
        market.add(n, "BSE", "9", "B", isin(9))
        if n >= 6:
            market.add(n, "NSE", "LATE", "EQ", isin(9))
    market.finish()
    assert get(market, "market, days_13m", "9", 5) == ("bse_only", 6)
    assert get(market, "market, days_13m", "LATE", 6) == ("common", 7)


def test_listing_day_is_left_out(market):
    for n in range(5):
        market.add(n, "NSE", "IPO", "EQ", isin(1), 90000 if n == 0 else 1000)
        market.add(n, "BSE", "1", "A", isin(1))
    market.con.execute("update daily_prices set prev_close = 0 where exchange = 'BSE' "
                       "and trade_date = ?", [day(0)])
    market.finish()
    assert get(market, "volume", "IPO", 0) is None
    assert get(market, "days_13m, tov_13m", "IPO", 4) == (4, 0.02)


def test_restricted_days_are_all_delivered_but_never_a_spike(market):
    for n in range(12):
        held = 5 <= n < 10
        market.add(n, "NSE", "MOVES", "BE" if held else "EQ", isin(7), 1000,
                None if held else (800 if n == 11 else 400))
    market.finish()
    assert get(market, "restricted, dpct, spike, spike_count", "MOVES", 7) == (True, 100, None, 0)
    # The five days at 100% are left out: (400 * 6 + 800) / 7 days = 457.
    assert get(market, "dpct_13m", "MOVES", 11)[0] == pytest.approx(3200 / 70)
    assert get(market, "spike, recent_restricted, recent_days", "MOVES", 11) == (1.75, 5, 12)


def test_reports_skip_stocks_that_changed_series_recently(market):
    for n in range(20):
        for number, code in ((1, "NEVER"), (2, "ALWAYS"), (3, "ENTERED"), (4, "LEFT")):
            held = {"NEVER": False, "ALWAYS": True, "ENTERED": n >= 10, "LEFT": n < 10}[code]
            series, delivered = ("BE", None) if held else ("EQ", 400)
            volume = 1000 if n < 19 else 9000
            market.add(n, "NSE", code, series, isin(number), volume, delivered)
            market.add(n, "BSE", str(number), "A", isin(number), volume, 400)
    market.finish()
    rules, _ = formulas.load("agreed")
    rules["reports"]["volume_spike"]["rule"] = "(tw + tw_prev1) / 2 >= 2 * tw_3m"
    formulas.build(market.con, rules, "picks")
    found = market.con.execute("select distinct symbol from picks where day = ? "
                               "and report = 'volume_spike' order by 1", [day(19)]).fetchall()
    assert found == [("ALWAYS",), ("NEVER",)]


def test_show_and_out_of_date_figures(market, capsys):
    for n in range(3):
        market.add(n, "NSE", "ONE", "EQ", isin(1))
    with pytest.raises(LoadError, match="prepare"):
        metrics.show(market.con, "ONE", None)
    market.finish()
    capsys.readouterr()
    metrics.show(market.con, "one", day(1))
    assert "ONE on 2026-06-02  (nse-only" in capsys.readouterr().out
    market.add(3, "NSE", "ONE", "EQ", isin(1))
    with pytest.raises(LoadError, match="prepare"):
        metrics.show(market.con, "ONE", None)
