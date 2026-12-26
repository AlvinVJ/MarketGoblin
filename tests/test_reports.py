"""The report runner: reports are files, and need no Python changes."""

import csv
import re

import pytest
from test_metrics import Market, day, isin

from market_goblin import formulas, metrics, prepare, reports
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
    return {re.sub(r"_\d{4}-\d\d-\d\d_", "_", p.name): list(csv.DictReader(p.open(encoding="utf-8-sig")))
            for p in paths}


def test_volume_spike(market):
    rows = run(market, "volume_spike")["VolumeSpike_NSE_BSE_COMMON.csv"]
    assert [r["Symbol"] for r in rows] == ["BIG"]
    # Trade size: 18 days at 11,000 rupees, then 2 at 55,000.
    assert rows[0]["Rupees per trade, 2-day avg"] == "55000.0"
    assert rows[0]["Rupees per trade, 3-month avg"] == "15400.0"
    assert rows[0]["Times normal"] == "3.57"


def test_quiet_day_writes_headings_only(market):
    assert run(market, "volume_spike", day(10)) == {"VolumeSpike_NSE_BSE_COMMON.csv": []}
    text = (market.folder / "out" / "2026-06-11" / "VolumeSpike_2026-06-11_NSE_BSE_COMMON.csv"
            ).read_text(encoding="utf-8-sig")
    assert text.startswith("Date,ISIN,Symbol")


def test_new_report_is_just_a_file(market):
    (market.reports / "cheap.toml").write_text(TRIAL)
    with pytest.raises(LoadError, match="run `prepare` first"):
        run(market, "cheap")
    metrics.fill(market.con, market.reports)
    out = run(market, "all")
    assert set(out) == {"cheap_NSE_BSE_COMMON.csv", "cheap_NSE_ONLY.csv", "VolumeSpike_NSE_BSE_COMMON.csv"}
    assert out["cheap_NSE_BSE_COMMON.csv"] == [{"Symbol": "FALLS", "Fall": "3.0"}]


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


OLD_MAIN = (
    "Date|ISIN|BSE code|Bsc Name|Nse Symbol|Close|Gain%|Total Traders|Qty/Trader|Total Vol|"
    "1Day DT|1Week DT|1Month DT|3Month DT|13Month DT|1Day D%|1Week D%|1Month D%|3Month D%|"
    "13Month D%|1Day TW|1Week TW|1Month TW|3Month TW|13Month TW|1Day TO|1Week TO|1Month TO|"
    "3Month TO|13Month TO|AVG PRICE|13 M AVG VOL|PERCENT SPIKE|VINOD 3M|VINOD 13M|VINOD TW|"
    "V.PRICE|DEL SPIKE COUNT|DT|SMA 20:10|SHRINK VOLUME").split("|")


@pytest.fixture
def shipped(tmp_path):
    """Stocks made to match each report in the repo, on day 59."""
    market = Market(tmp_path)

    def add(n, number, code, volume, trades, delivered, price, nse="EQ", bse="A"):
        for exchange, name, series in (("NSE", code, nse), ("BSE", f"50000{number}", bse)):
            if series:
                market.add(n, exchange, name, series, isin(number), volume, delivered, price)
                market.con.execute("update daily_prices set trades = ? where trade_date = ? "
                                   "and exchange = ? and code = ?",
                                   [trades, day(n), exchange, name])

    for n in range(60):
        late = n >= 55
        # RISER: bigger trades and more turnover in the last 5 days, price up 8% in 4 days.
        add(n, 1, "RISER", 4000 if late else 1000, 20 if late else 10, 2000 if late else 400,
            108 if n == 59 else 100)
        # DRY: delivery spikes on most early days, then almost no turnover on the last.
        add(n, 2, "DRY", 100 if n == 59 else 1000, 10, 50 if n == 59 else (600 if n % 3 else 100),
            100)
        # MOVED: entered BE halfway.
        add(n, 3, "MOVED", 1000, 10, None if n >= 45 else 400, 100, "BE" if n >= 45 else "EQ",
            None)
    market.reports = formulas.REPORTS
    market.finish()
    return market


def test_shipped_reports_pick_the_right_stocks(shipped):
    out = run(shipped, "all")
    assert [r["Nse Symbol"] for r in out["TradeWorthMovement_NSE_BSE_COMMON.csv"]] == ["RISER"]
    assert out["TradeWorthMovement_NSE_BSE_COMMON.csv"][0]["Price change %, 4 days"] == "8.0"
    assert out["TradeWorthMovement_BSE_ONLY.csv"] == []
    assert [r["Nse Symbol"] for r in out["Shrink_volume_NSE_BSE_COMMON.csv"]] == ["DRY"]


def test_main_keeps_the_old_columns_and_lists_everything(shipped):
    out = run(shipped, "main")
    common = out["REPORT_NSE_BSE_COMMON.csv"]
    assert list(common[0])[:len(OLD_MAIN)] == OLD_MAIN
    assert [r["Nse Symbol"] for r in common] == ["DRY", "RISER"]
    assert common[0]["BSE code"] == "500002"
    moved, = out["REPORT_NSE_ONLY.csv"]
    assert (moved["Nse Symbol"], moved["BSE code"], moved["PERCENT SPIKE"]) == ("MOVED", "", "")
    assert (moved["1Day D%"], moved["Restricted"], moved["Series changed recently"]) == (
        "100.0", "yes", "yes")


def test_shrink_volume_200_day_high(tmp_path):
    market = Market(tmp_path)
    for n in range(210):
        # QUIET is at its quietest on day 205. NEW starts on day 20 and is quiet then too.
        market.add(n, "NSE", "QUIET", "EQ", isin(1), 100 if n == 205 else 1000, 50)
        if n >= 20:
            market.add(n, "NSE", "NEW", "EQ", isin(2), 100 if n == 205 else 1000, 50)
        # SHORT has 150 days. It is quiet on day 100, and its quietest on day 209.
        if n >= 60:
            market.add(n, "NSE", "SHORT", "EQ", isin(3), 50 if n == 209 else 300 if n == 100 else 1000, 50)
    market.reports = formulas.REPORTS
    market.finish()

    def column(n):
        rows = run(market, "main", day(n))["REPORT_NSE_ONLY.csv"]
        return {r["Nse Symbol"]: r["Shrink volume 200-day high"] for r in rows}

    # A stock with less than 200 days is compared with all the days it has.
    assert column(205)["QUIET"] == "True" and column(205)["NEW"] == "True"
    assert column(206)["QUIET"] == "False" and column(206)["NEW"] == "False"
    assert column(100)["SHORT"] == "True"          # its quietest day so far, 41 days in
    assert column(150)["SHORT"] == "False"
    assert column(209)["SHORT"] == "True"          # 150 days of history, highest today
    # QUIET's quieter day 205 is still inside its last 200 days on day 209.
    assert column(209)["QUIET"] == "False"


def test_a_later_split_does_not_change_the_published_figures(shipped):
    (shipped.folder / "fix.toml").write_text(
        f'[[correction]]\nlisting = "NSE:RISER"\nex_date = {day(59)}\nshares = 2\n')
    columns = ("Close", "Total Vol", "Qty/Trader", "AVG PRICE", "13 M AVG VOL", "1Day TW")

    def figures():
        row = run(shipped, "main", day(50))["REPORT_NSE_BSE_COMMON.csv"][1]
        return [row[c] for c in columns]

    before = figures()

    prepare.run(shipped.con, shipped.folder, shipped.folder / "fix.toml")
    metrics.fill(shipped.con, shipped.reports)
    assert figures() == before
