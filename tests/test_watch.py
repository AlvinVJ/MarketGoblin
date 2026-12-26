"""Watchlists (used by ShrinkThenSurge): the watchlist stage. Windows are small here so each rule is easy to see.

Normal days have steadily rising volume, so they never set a shrink high. A dip in volume
does. Prices are set by hand to control the "close above the trigger day" rule.
"""

import pytest
from test_metrics import Market, day, isin

from market_goblin import formulas, metrics, reports
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")
DIPS = {"A": {10: 800, 20: 800},       # two separate triggers
        "B": {20: 800, 22: 500},       # the second replaces the first
        "C": {10: 800},                # qualifies only on its 4th session, after a 3-day watch
        "D": {3: 800}}                 # too little history to trigger
PRICES = {"A": {10: 100, 11: 100, 12: 105, 13: 110, 20: 100, 21: 106},
          "B": {20: 100, 21: 90, 22: 95, 23: 96},
          "C": {10: 100},
          "D": {3: 100, 4: 130}}


@pytest.fixture
def market(tmp_path):
    market = Market(tmp_path)
    for number, code in enumerate(DIPS, 1):
        for n in range(30):
            volume = DIPS[code].get(n, 1000 + 10 * n)
            price = PRICES[code].get(n, 100)
            market.add(n, "NSE", code, "EQ", isin(number), volume, 400, price)
            market.add(n, "BSE", str(number), "A", isin(number), volume, 400, price)
    market.finish()
    return market


def lists(market, lists, high="5 sessions"):
    """Build with only the given watchlists. `high` is the period behind the shrink high."""
    settings, _ = formulas.load(metrics.RULES, reports=market.folder / "none")
    settings["periods"]["high"] = high
    settings["history"]["high_max"] = ["max(shrink)", "high"]
    settings["watch"] = lists
    formulas.build(market.con, settings, "picks")


def one(**change):
    """A watchlist called w that triggers on a shrink high, with small windows."""
    return {"w": {"trigger": "shrink >= high_max", "needs_history": "high", "watch_window":
                  "3 sessions", "rule": "close > w_close"} | change}


def watched(market, high="5 sessions", **change):
    lists(market, one(**change), high)
    found = market.con.execute(
        "select symbol, sn, w_trigger, w_flag, w_day, w_sessions "
        "from worked order by symbol, sn").fetchall()
    return {(symbol, n - 1): (trigger, flag, since, started)
            for symbol, n, trigger, flag, started, since in found}


def flags(market, **change):
    return sorted((s, n, v[3], v[2]) for (s, n), v in watched(market, **change).items() if v[1])


def triggers(market, **change):
    return sorted((s, n) for (s, n), v in watched(market, **change).items() if v[0])


def test_a_shrink_high_triggers_the_watch(market):
    assert triggers(market) == [("A", 10), ("A", 20), ("B", 20), ("B", 22), ("C", 10)]


def test_flagged_on_the_first_qualifying_day_only(market):
    # A: day 12 is the first close above 100. Day 13 is higher still, but A is dropped.
    # A is watched again after its second trigger on day 20, and flagged on day 21.
    assert [f for f in flags(market) if f[0] == "A"] == [
        ("A", 12, day(10), 2), ("A", 21, day(20), 1)]


def test_the_trigger_day_is_not_checked_and_a_newer_trigger_replaces_the_old(market):
    # B: 95 on the second trigger day beats the first trigger's close (100)? No, and it is not
    # checked anyway. Day 23 beats the new price (95) but not the old one (100).
    assert [f for f in flags(market) if f[0] == "B"] == [("B", 23, day(22), 1)]


def test_the_watch_ends_after_the_window(market):
    fourth = "sn - w_sn = 4"          # true only on the 4th session after the trigger
    assert [f for f in flags(market, rule=fourth) if f[0] == "C"] == []
    assert [f for f in flags(market, rule=fourth, watch_window="4 sessions") if f[0] == "C"] == [
        ("C", 14, day(10), 4)]


def test_not_enough_history_cannot_trigger(market):
    assert ("D", 3) not in triggers(market)               # its 4th session is the earliest
    assert ("D", 3) in triggers(market, high="2 sessions")


def test_the_window_sizes_are_settings(market):
    assert ("A", 10) not in triggers(market, high="20 sessions")
    assert flags(market, rule="false") == []
    # With a long watch, A's second trigger (day 20) still replaces its first.
    assert [f[1] for f in flags(market, watch_window="10 sessions") if f[0] == "A"] == [12, 21]


@pytest.mark.parametrize("change", [{"watch_window": "200 days"}, {"watch_window": "ten"},
                                    {"watch_window": "0 sessions"}])
def test_bad_windows_are_refused(market, change):
    with pytest.raises(LoadError, match="number of sessions"):
        watched(market, **change)


def test_a_watchlist_must_be_complete_and_name_a_real_period(market):
    with pytest.raises(LoadError, match="needs trigger, watch_window and rule"):
        lists(market, {"w": {"trigger": "true", "rule": "true"}})
    with pytest.raises(LoadError, match="needs trigger, watch_window and rule"):
        lists(market, one(extra="x"))
    with pytest.raises(LoadError, match="not in \\[periods\\]"):
        watched(market, needs_history="nowhere")
    with pytest.raises(LoadError, match="lowercase"):
        lists(market, {"Bad Name": one()["w"]})


def test_a_name_cannot_clash_with_an_existing_column(market):
    settings, _ = formulas.load(metrics.RULES, reports=market.folder / "none")
    settings["periods"]["high"] = "5 sessions"
    settings["history"]["high_max"] = ["max(shrink)", "high"]
    settings["history"]["w_flag"] = ["count(*)", "high"]
    settings["watch"] = one()
    with pytest.raises(LoadError, match="w_flag already exists as a column"):
        formulas.build(market.con, settings, "picks")


def test_without_needs_history_a_new_stock_can_trigger(market):
    plain = one()["w"] | {"trigger": "shrink >= high_max"}
    del plain["needs_history"]
    lists(market, {"w": plain})
    early = market.con.execute(
        "select count(*) from worked where w_trigger and sn <= 4").fetchone()[0]
    assert early > 0                      # day 1 of every stock is its own highest


def test_two_watchlists_work_side_by_side_and_do_not_disturb_each_other(market):
    alone = flags(market)
    both = one() | {"x": {"trigger": "shrink >= high_max", "needs_history": "high",
                          "watch_window": "1 sessions", "rule": "close > x_close"}}
    lists(market, both)
    rows = market.con.execute(
        "select symbol, sn - 1, w_flag, x_flag from worked order by symbol, sn").fetchall()
    assert sorted((s, n) for s, n, w, x in rows if w) == sorted((s, n) for s, n, *_ in alone)
    # With a 1 session watch, only a rise on the very next day counts: A day 12 is too late.
    assert [(s, n) for s, n, w, x in rows if x and s == "A"] == [("A", 21)]


def test_the_report_lists_flagged_stocks_for_every_group(market, tmp_path):
    definitions = tmp_path / "definitions"
    definitions.mkdir()
    (definitions / "shrink_then_surge.toml").write_text(
        (formulas.REPORTS / "shrink_then_surge.toml").read_text(encoding="utf-8"), encoding="utf-8")
    paths = reports.run(market.con, "shrink_then_surge", day(21), tmp_path / "out", definitions)
    assert sorted(p.name for p in paths) == [
        "ShrinkThenSurge_2026-06-22_BSE_ONLY.csv", "ShrinkThenSurge_2026-06-22_NSE_BSE_COMMON.csv",
        "ShrinkThenSurge_2026-06-22_NSE_ONLY.csv"]
