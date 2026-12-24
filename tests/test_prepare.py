"""Joining ISINs, reading corporate actions, and adjusting prices."""

import zipfile
from datetime import date, timedelta

import pytest

from market_goblin import action_files, db, formulas, prepare
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")

START = date(2026, 11, 2)
OLD, NEW, BONUS = "INE00M901018", "INE00M901026", "INE111101011"


def day(n):
    return START + timedelta(days=n)


@pytest.mark.parametrize("text, shares", [
    ("Stock  Split From Rs.10/- to Rs.2/-", 5),
    ("FVSPLT FRM RS 10 TO RE 1", 10),
    ("FV SPLT FRM RS 5 TO 2", 2.5),
    ("FVSPLT FRMRS 2 TO RE 1", 2),
    ("FV SPLT FRM RS10 TO RE1", 10),
    ("Bonus issue 3:1", 4),
    ("BONUS 1:4", 1.25),
    ("SCH AGMT-BONUS NCRPS 1:1", None),
    ("RIGHTS 1:5 @ PRM RS 38/-", None),
    ("Consolidation of Shares", None),
])
def test_share_change_from_text(text, shares):
    assert action_files.share_change(text) == shares


def add(con, n, exchange, code, isin, price, previous, volume=1000, series=None):
    con.execute("insert into daily_prices values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [day(n), exchange, code, series or ("EQ" if exchange == "NSE" else "A"), isin,
                 code, code, price, price, price, price, price, previous, volume,
                 price * volume, 10, volume // 2])


@pytest.fixture
def con(tmp_path):
    """SPLIT goes 1:5 with a new ISIN on day 10. EXTRA has a 1:1 bonus on day 10."""
    con = db.connect(tmp_path / "t.duckdb")
    for n in range(20):
        after = n >= 10
        for exchange, code in (("NSE", "SPLIT"), ("BSE", "500001")):
            add(con, n, exchange, code, NEW if after else OLD, 100 if after else 500,
                100 if n > 10 else 500, 5000 if after else 1000)
        add(con, n, "NSE", "EXTRA", BONUS, 50 if after else 100, 50 if n > 10 else 100)
    return con


def nse(folder, on, *lines):
    folder = folder / "nse"
    folder.mkdir(parents=True, exist_ok=True)
    head = "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE"
    with zipfile.ZipFile(folder / f"PR{on:%d%m%y}.zip", "w") as z:
        z.writestr(f"bc{on:%d%m%Y}.csv", "\n".join([head, *lines]))


def line(symbol, ex_date, purpose, series="EQ"):
    return f"{series},{symbol},Name,,,,{ex_date},,,{purpose}"


def bse(folder, *rows):
    (folder / "bse").mkdir(parents=True, exist_ok=True)
    (folder / "bse" / "list.csv").write_text(
        "Security Code,Security Name,Ex Date,Purpose\n" + "\n".join(rows))


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "actions"
    nse(folder, day(10), line("SPLIT", day(10), "FVSPLT FRM RS 10 TO RS 2"),
        line("SPLIT", day(10), "FVSPLT FRM RS 10 TO RS 2", "BE"),
        line("EXTRA", f"{day(10):%d/%m/%Y}", "BONUS 1:1"))
    bse(folder, f"500001,SPLIT,{day(10):%d %b %Y},Stock  Split From Rs.10/- to Rs.2/-")
    return folder


def run(con, folder, corrections="none.toml"):
    prepare.run(con, folder, folder / corrections)


def prices(con, code, column="close"):
    return [float(v) for v, in con.execute(
        f"select {column} from prices where code = ? order by trade_date", [code]).fetchall()]


def test_history_is_joined_and_adjusted_once(con, files):
    run(con, files)
    assert con.execute("select count(distinct stock) from prices where code = 'SPLIT'"
                       ).fetchone() == (1,)
    assert set(prices(con, "SPLIT")) == set(prices(con, "500001")) == {100}
    assert set(prices(con, "SPLIT", "prev_close")) == {100}
    assert set(prices(con, "SPLIT", "volume")) == {5000}
    assert set(prices(con, "EXTRA")) == {50}
    assert set(prices(con, "EXTRA", "prev_close")) == {50}
    before = con.execute("select * from price_factors order by all").fetchall()
    run(con, files)
    assert con.execute("select * from price_factors order by all").fetchall() == before


def test_other_companies_are_not_joined(con, files):
    for n in range(20, 25):
        add(con, n, "NSE", "SPLIT", "INE999901011", 10, 10)
    run(con, files)
    assert con.execute("select count(distinct stock) from prices where code = 'SPLIT'"
                       ).fetchone() == (2,)


def test_split_and_bonus_on_one_day_multiply(con, files):
    nse(files, day(10), line("EXTRA", day(10), "BONUS 3:1"),
        line("EXTRA", day(10), "FVSPLT FRM RS 10 TO RS 2"))
    con.execute("update daily_prices set close = 5, open = 5 where code = 'EXTRA' "
                "and trade_date >= ?", [day(10)])
    run(con, files)
    assert set(prices(con, "EXTRA")) == {5}


def test_postponed_action_uses_the_last_date_listed(tmp_path):
    nse(tmp_path, day(1), line("A", day(3), "BONUS 1:1"))
    nse(tmp_path, day(2), line("A", day(5), "BONUS 1:1"))
    nse(tmp_path, day(5), line("A", day(5), "BONUS 1:1"))
    assert [a.ex_date for a in action_files.read_nse(tmp_path / "nse")] == [day(5)]


def test_unmatched_and_unexplained_moves_are_listed(con, files):
    nse(files, day(10), line("SPLIT", day(10), "CONSOLIDATION"))
    bse(files, f"500001,SPLIT,{day(10):%d %b %Y},Consolidation of Shares")
    run(con, files)
    text = (files / "review.csv").read_text(encoding="utf-8-sig")
    assert "no ratio in the files" in text
    assert "price jump with no corporate action" in text  # EXTRA
    assert set(prices(con, "EXTRA")) == {50, 100}


def test_correction_by_hand_wins(con, files):
    (files / "mine.toml").write_text(
        f'[[correction]]\nlisting = "NSE:EXTRA"\nex_date = {day(10)}\nshares = 1\n')
    run(con, files, "mine.toml")
    assert set(prices(con, "EXTRA")) == {50, 100}
    (files / "mine.toml").write_text('[[correction]]\nlisting = "EXTRA"\n')
    with pytest.raises(LoadError, match="correction 1 needs"):
        run(con, files, "mine.toml")


def test_formulas_can_use_joined_history(con, files):
    changed, _ = formulas.load("agreed")
    with pytest.raises(LoadError, match="prepare"):
        formulas.build(con, changed, "picks")
    run(con, files)
    changed["history"]["days"] = ["count(*)", "13m"]
    formulas.build(con, changed, "picks")
    last = "select days, gain from worked where symbol = 'SPLIT' and day = ?"
    assert con.execute(last, [day(10)]).fetchone() == (11, 0)
    baseline, _ = formulas.load("baseline")
    baseline["history"]["days"] = ["count(*)", "13m"]
    formulas.build(con, baseline, "picks")
    assert con.execute(last, [day(10)]).fetchone() == (1, -80)
