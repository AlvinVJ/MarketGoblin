"""Fill daily_metrics: every measure the reports need, one row per stock per day."""

import json
from datetime import date

from . import formulas
from .errors import LoadError
from .prepare import check_current

RULES = "agreed"
AVERAGES = tuple(f"{measure}_{period}" for measure in ("dt", "dpct", "tw", "tov")
                 for period in ("5d", "1w", "1m", "3m", "13m"))
LABELS = {
    "close": "Close", "gain": "Gain %", "volume": "Volume", "trades": "Trades",
    "qty": "Shares per trade", "spike": "Percent spike", "spike_count": "Spike count, 3 months",
    "vinod_3m": "VINOD 3M", "vinod_13m": "VINOD 13M", "vinod_tw": "VINOD TW",
    "v_price": "V.PRICE", "dt_ratio": "DT, 1 week / 3 months", "sma": "SMA 20:10",
    "avg_volume": "13 M AVG VOL", "shrink": "Shrink volume",
}


def fingerprint(settings: dict) -> str:
    """The formulas behind the figures. Report rules can change without a new `prepare`."""
    kept = {k: v for k, v in settings.items() if k not in ("reports", "every_report")}
    return json.dumps(kept, sort_keys=True)


def fill(con, reports=formulas.REPORTS) -> int:
    settings, _ = formulas.load(RULES, reports=reports)
    formulas.build(con, settings, "picks", AVERAGES)
    names = [(name, kind) for name, kind, *_ in con.execute("describe worked").fetchall()]
    helpers = [name for name, _ in names if name.startswith("first_")]
    # Adding up decimals leaves noise in the last digits, which differs from run to run and
    # can tip a value such as 0.98315 either way when a report rounds it.
    steady = ", ".join(f'case when abs("{n}") < 1000 then round("{n}", 10) '
                       f'else round("{n}", 6) end as "{n}"'
                       for n, kind in names if kind == "DOUBLE" and n not in helpers)
    # Free the old table's space first, so the file does not keep growing.
    # Without its formulas, a table left half made by a stop is known to be out of date.
    con.execute("drop table if exists metrics_formulas")
    con.execute("drop table if exists daily_metrics")
    con.execute("checkpoint")
    con.execute(f"""create table daily_metrics as
        select * exclude (sn, {', '.join(f'"{h}"' for h in helpers)}) 
          replace ({steady}) rename (isin as stock)
        from worked order by day, stock""")
    con.execute("drop table worked")
    con.execute("create or replace table metrics_formulas as select ? as formulas",
                [fingerprint(settings)])
    return con.execute("select count(*) from daily_metrics").fetchone()[0]


def show(con, name: str, day: date | None) -> None:
    check_current(con)
    if not con.execute("select 1 from duckdb_tables() where table_name = 'daily_metrics'"
                       ).fetchone():
        raise LoadError("Run first: python -m market_goblin prepare")
    cursor = con.execute(
        "select * from daily_metrics where symbol = ? and day <= ? "
        "order by day desc, market limit 1", [name.upper(), day or date.max])
    row = cursor.fetchone()
    if row is None:
        raise LoadError(f"No figures for {name.upper()}" + (f" up to {day}" if day else ""))
    value = dict(zip((c[0] for c in cursor.description), row))

    def number(key):
        found = value[key]
        return "-" if found is None else f"{found:,.2f}"

    print(f"{value['symbol']} on {value['day']}  ({value['market'].replace('_', '-')}, "
          f"ISIN {value['listed_isin']}, {value['days_13m']} days of history in 13 months)")
    if value["restricted"]:
        print("Restricted: every trade is delivered, so it cannot show a delivery spike.")
    if 0 < value["recent_restricted"] < value["recent_days"]:
        print(f"Reports skip it: restricted on {value['recent_restricted']} of its last "
              f"{value['recent_days']} days, so its averages mix two sets of rules.")
    print()
    for key, label in LABELS.items():
        print(f"{label:<24}{number(key):>18}")
    print("\n" + " " * 24 + "".join(f"{h:>14}" for h in
                                   ("1 day", "1 week", "1 month", "3 months", "13 months")))
    for key, label in (("dt", "DT, crore"), ("dpct", "D%"), ("tw", "TW, rupees"),
                       ("tov", "TO, crore")):
        cells = [key, *(f"{key}_{p}" for p in ("1w", "1m", "3m", "13m"))]
        print(f"{label:<24}" + "".join(f"{number(c):>14}" for c in cells))
