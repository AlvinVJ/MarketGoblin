"""Formulas from TOML, and comparing an experiment with the baseline."""

from datetime import date, timedelta

import pytest

from market_goblin import compare, db, formulas, prepare
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")

START = date(2026, 1, 5)


@pytest.fixture
def con(tmp_path):
    """Two NSE stocks for 30 days. RISE jumps in quantity per trade on the last two."""
    con = db.connect(tmp_path / "t.duckdb")
    for n in range(30):
        for symbol, isin in (("RISE", "INE1"), ("FLAT", "INE2")):
            for exchange, series in (("NSE", "EQ"), ("BSE", "A")):
                volume = 1000 * (10 if symbol == "RISE" and n >= 28 else 1)
                con.execute(
                    "insert into daily_prices values (?,?,?,?,?,?,?,1,1,1,?,1,?,?,?,?,?)",
                    [START + timedelta(days=n), exchange, symbol, series, isin, symbol, symbol,
                     100 + n, 99 + n, volume, volume * 100, 10, 100 + 10 * n])
    return con


def value(con, column, symbol="FLAT", n=29):
    return con.execute(f"select {column} from worked where symbol = ? and day = ?",
                       [symbol, START + timedelta(days=n)]).fetchone()[0]


def settings(**periods):
    result, _ = formulas.load("baseline")
    result["periods"].update(periods)
    return result


def write(folder, text):
    (folder / "baseline.toml").write_text(
        (formulas.FOLDER / "baseline.toml").read_text(encoding="utf-8"), encoding="utf-8")
    (folder / "mine.toml").write_text(text, encoding="utf-8")
    return folder


def test_baseline_selects_the_volume_spike(con):
    formulas.build(con, settings(), "picks")
    rows = con.execute("select symbol, day from picks where report = 'volume_spike'").fetchall()
    assert rows == [("RISE", START + timedelta(days=28)), ("RISE", START + timedelta(days=29))]


@pytest.mark.parametrize("period, days", [
    ("5 sessions", range(25, 30)),
    ("5 sessions before today", range(24, 29)),
    ("7 days", range(23, 30)),
    ("7 days before today", range(22, 29)),
    ("7 days including first day", range(22, 30)),
])
def test_periods_cover_the_right_days(con, period, days):
    formulas.build(con, settings(**{"1w": period}), "picks")
    # Both exchanges deliver 100 + 10n of 1,000 shares on day n.
    expected = sum(10 + n for n in days) / len(days)
    changed = settings(**{"1w": period})
    changed["columns"]["probe"] = "dpct_1w"
    formulas.build(con, changed, "picks")
    assert value(con, "probe") == pytest.approx(expected)


def test_every_aggregate_in_a_formula_covers_the_period(con):
    changed = settings(**{"1w": "2 sessions"})
    changed["averages"]["dpct"] = "100 * sum(delivery) / sum(volume)"
    changed["columns"]["probe"] = "dpct_1w"
    formulas.build(con, changed, "picks")
    # Day 27 delivers 370 of 1,000 shares; day 28 delivers 380 of 10,000.
    assert value(con, "probe", "RISE", 28) == pytest.approx(100 * 750 / 11000)


def test_earlier_values_count_trading_days(con):
    changed = settings()
    changed["columns"]["probe"] = "close - close_prev4"
    formulas.build(con, changed, "picks")
    assert value(con, "probe") == 4


def test_compare_shows_added_and_dropped(con, tmp_path, capsys):
    folder = write(tmp_path, '[reports.volume_spike]\nrule = "gain > 0 and qty < 500"\n')
    compare.run(con, "mine", days=1, folder=folder)
    out = capsys.readouterr().out
    assert "Changed: reports.volume_spike.rule" in out
    assert "+ volume_spike, Common: FLAT" in out
    assert "- volume_spike, Common: RISE" in out


@pytest.mark.parametrize("text, message", [
    ("[avarages]\ndt = 'avg(dt)'\n", "no section"),
    ("[averages]\ndt = 'avg(dt)'\n", "changes nothing"),
    ("[averages]\ndt = 'dt'\n", "Needs an average"),
    ("[averages]\ndt = 'avg(nothing)'\n", "nothing"),
    ("[periods]\n1w = '1 fortnight'\n", "cannot read"),
])
def test_mistakes_are_explained(con, tmp_path, text, message):
    with pytest.raises(LoadError, match=message):
        compare.run(con, "mine", folder=write(tmp_path, text))


def test_every_experiment_in_the_repo_runs(con, tmp_path):
    prepare.run(con, tmp_path, tmp_path / "none.toml")
    for path in formulas.FOLDER.glob("*.toml"):
        formulas.build(con, formulas.load(path.stem)[0], "picks")
