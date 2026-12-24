"""The report runner: reports are files, and need no Python changes."""

import csv

import pytest
from test_metrics import Market, day, isin

from market_goblin import formulas, metrics, reports
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")

SPIKE = (formulas.REPORTS / "volume_spike.toml").read_text(encoding="utf-8")
TRIAL = '''title = "Cheap"
groups = ["common", "nse_only"]
rule = "close < close_prev3"
order = "close"
top = 2
[columns]
"Symbol" = "symbol"
"Fall" = "round(close_prev3 - close, 1)"
'''


@pytest.fixture
def market(tmp_path):
    """BIG trades five times bigger on the last two days, and its price rises."""
    market = Market(tmp_path)
    for n in range(20):
        for number, code in ((1, "BIG"), (2, "SAME"), (3, "FALLS")):
            volume = 5000 if code != "SAME" and n >= 18 else 1000
            price = {"BIG": 110, "SAME": 110, "FALLS": 100 - n}[code]
            market.add(n, "NSE", code, "EQ", isin(number), volume, 400, price)
            market.add(n, "BSE", str(number), "A", isin(number), volume, 400, price)
    market.reports = tmp_path / "definitions"
    market.reports.mkdir()
    (market.reports / "volume_spike.toml").write_text(SPIKE, encoding="utf-8")
    market.finish()
    return market


def run(market, name, on=None):
    paths = reports.run(market.con, name, on, market.folder / "out", market.reports)
    return {p.name: list(csv.DictReader(p.open(encoding="utf-8-sig"))) for p in paths}


def test_volume_spike(market):
    rows = run(market, "volume_spike")["volume_spike_common.csv"]
    assert [r["Symbol"] for r in rows] == ["BIG"]
    # Trade size: 18 days at 11,000 rupees, then 2 at 55,000.
    assert rows[0]["Rupees per trade, 2-day avg"] == "55000.0"
    assert rows[0]["Rupees per trade, 3-month avg"] == "15400.0"
    assert rows[0]["Times normal"] == "3.57"


def test_quiet_day_writes_headings_only(market):
    assert run(market, "volume_spike", day(10)) == {"volume_spike_common.csv": []}
    text = (market.folder / "out" / day(10).isoformat() / "volume_spike_common.csv").read_text(
        encoding="utf-8-sig")
    assert text.startswith("Date,ISIN,Symbol")


def test_new_report_is_just_a_file(market):
    (market.reports / "cheap.toml").write_text(TRIAL)
    with pytest.raises(LoadError, match="run `prepare` first"):
        run(market, "cheap")
    metrics.fill(market.con, market.reports)
    out = run(market, "all")
    assert set(out) == {"cheap_common.csv", "cheap_nse_only.csv", "volume_spike_common.csv"}
    assert out["cheap_common.csv"] == [{"Symbol": "FALLS", "Fall": "3.0"}]


def test_running_twice_gives_the_same_file(market):
    path, = reports.run(market.con, "volume_spike", None, market.folder / "out", market.reports)
    first = path.read_bytes()
    reports.run(market.con, "volume_spike", None, market.folder / "out", market.reports)
    assert path.read_bytes() == first


def test_later_days_do_not_change_a_report(market):
    before = run(market, "volume_spike", day(19))
    for n in range(20, 30):
        for exchange, code, series in (("NSE", "BIG", "EQ"), ("BSE", "1", "A")):
            market.add(n, exchange, code, series, isin(1), 90000, 400, 300)
    with pytest.raises(LoadError, match="prepare"):
        run(market, "volume_spike", day(19))
    market.finish()
    assert run(market, "volume_spike", day(19)) == before


@pytest.mark.parametrize("name, on, text, message", [
    ("nothing", None, None, "No report called nothing. There are: volume_spike"),
    ("volume_spike", day(300), None, "no figures for"),
    ("bad", None, TRIAL.replace("title", "tittle"), "needs title"),
    ("bad", None, TRIAL.replace("nse_only", "nse"), "groups can be"),
    ("bad", None, TRIAL.replace('order = "close"\n', ""), "top needs an order"),
])
def test_mistakes_are_explained(market, name, on, text, message):
    if text:
        (market.reports / "bad.toml").write_text(text)
    with pytest.raises(LoadError, match=message):
        run(market, name, on)


def test_changed_formulas_need_prepare(market, monkeypatch):
    real = formulas.load

    def changed(*args, **kwargs):
        settings, changes = real(*args, **kwargs)
        settings["periods"]["3m"] = "2 months"
        return settings, changes

    monkeypatch.setattr(formulas, "load", changed)
    with pytest.raises(LoadError, match="formulas have changed"):
        run(market, "volume_spike")
