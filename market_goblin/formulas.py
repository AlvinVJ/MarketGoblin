"""Work out which stocks each report selects, from formulas kept in a TOML file."""

import copy
import re
import tomllib
from pathlib import Path

from .config import ROOT
from .errors import LoadError
from .prepare import check_current

FOLDER = ROOT / "experiments"
BASE = ["volume", "turnover", "trades", "delivery", "close", "prev_close", "close_both"]
AGGREGATE = re.compile(r"\b(avg|sum|count|min|max|median|mad|mode|stddev|quantile_cont)\(", re.I)
PERIOD = re.compile(r"(\d+) (days?|months?|sessions?)( including first day)?( before today)?")


def _read(name: str, folder: Path) -> dict:
    path = folder / f"{name}.toml"
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in folder.glob("*.toml")))
        raise LoadError(f"No experiment called {name}. There are: {known}")
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as error:
        raise LoadError(f"{path.name}: {error}")


def load(name: str, folder: Path = FOLDER) -> tuple[dict, list[str]]:
    """Return (the baseline with the experiment's changes, what changed)."""
    formulas = _read("baseline", folder)
    if name == "baseline":
        return formulas, []
    changes: list[str] = []

    def merge(old: dict, new: dict, where: str) -> None:
        for key, value in new.items():
            here = f"{where}{key}"
            if isinstance(value, dict):
                if key not in old:
                    raise LoadError(f"{name}.toml: there is no section [{here}] in the baseline")
                merge(old[key], value, here + ".")
            elif old.get(key) != value:
                changes.append(here if key in old else f"{here} (new)")
                old[key] = value

    merge(formulas, copy.deepcopy(_read(name, folder)), "")
    if not changes:
        raise LoadError(f"{name}.toml changes nothing")
    return formulas, changes


def _first_session(name: str, text: str) -> tuple[str, str]:
    """Return SQL for the period's first session number, and where it ends."""
    match = PERIOD.fullmatch(text)
    if not match:
        raise LoadError(f"Period {name}: cannot read {text!r}")
    count, unit, inclusive, before = match.groups()
    end = "1 preceding" if before else "current row"
    if unit.startswith("session"):
        return f"s.sn - {int(count) - (0 if before else 1)}", end
    # "before today" counts back from the day before, as the old app does.
    shift = " - interval 1 day" if before and not inclusive else ""
    sign = ">=" if inclusive else ">"
    unit = unit.rstrip("s")
    return (f"(select min(t.sn) from sessions t "
            f"where t.day {sign} s.day{shift} - interval {count} {unit})", end)


def _names(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z_]\w*", text))


def _closing(text: str, start: int) -> int:
    """Return the position just after the bracket that closes the one at `start`."""
    depth = 0
    for position in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[position], 0)
        if depth == 0:
            return position + 1
    raise LoadError(f"Brackets do not match in: {text}")


def _over(calculation: str, first: str, end: str) -> str:
    """Make each aggregate in the calculation, such as sum(...), cover the period."""
    window = (f" over (partition by market, isin order by sn "
              f"range between {first} preceding and {end})")
    result, position = "", 0
    while match := AGGREGATE.search(calculation, position):
        stop = _closing(calculation, match.end() - 1)
        if where := re.match(r"\s*filter\s*(?=\()", calculation[stop:], re.I):
            stop = _closing(calculation, stop + where.end())
        result += calculation[position:stop] + window
        position = stop
    if not position:
        raise LoadError(f"Needs an average or other aggregate: {calculation}")
    return result + calculation[position:]


def _earlier(name: str, days: int) -> str:
    return _over(f"max({name})", str(days), f"{days} preceding") + f" as {name}_prev{days}"


def _source(con, data: dict) -> str:
    """Return SQL for the rows to read, with `key` as each stock's identity."""
    choices = {"history": ("isin", "stock"), "prices": ("published", "adjusted")}
    for name, allowed in choices.items():
        if data[name] not in allowed:
            raise LoadError(f"[data] {name} must be one of: {', '.join(allowed)}")
    if data["history"] == "stock" or data["prices"] == "adjusted":
        check_current(con)
    if data["prices"] == "adjusted":
        return f"(select *, {data['history']} as key from prices)"
    if data["history"] == "stock":
        return ("(select p.*, coalesce(s.stock, p.isin) as key "
                "from daily_prices p left join stocks s using (isin))")
    return "(select *, isin as key from daily_prices)"


def build(con, formulas: dict, table: str) -> None:
    """Create `table`: one row per selected stock, report and day."""
    source = _source(con, formulas["data"])
    periods = {n: _first_session(n, t) for n, t in formulas["periods"].items()}
    daily, averages = formulas["daily"], formulas["averages"]
    columns, history = formulas["columns"], formulas["history"]
    reports = formulas["reports"]

    used = set()
    for text in [*columns.values(), *(calc for calc, _ in history.values()),
                 *(r[k] for r in reports.values() for k in ("rule", "order") if k in r)]:
        used |= _names(text)
    # "dt_3m_prev1" needs "dt_3m" first.
    earlier = {m.groups() for m in (re.fullmatch(r"(\w+?)_prev(\d+)", n) for n in used) if m}
    used |= {name for name, _ in earlier}

    average_sql = [
        f"{_over(averages[measure], f'sn - first_{period}', end)} as {measure}_{period}"
        for measure in averages for period, (_, end) in periods.items()
        if f"{measure}_{period}" in used
    ]
    early = [_earlier(n, int(d)) for n, d in sorted(earlier) if n in BASE or n in daily]
    late = [_earlier(n, int(d)) for n, d in sorted(earlier) if not (n in BASE or n in daily)]
    for _, period in history.values():
        if period not in periods:
            raise LoadError(f"[history] uses period {period}, which is not in [periods]")
    history_sql = [
        f"{_over(calc, f'sn - first_{period}', periods[period][1])} as {name}"
        for name, (calc, period) in history.items()
    ]

    def listed(items):
        return "".join(f", {i}" for i in items)

    def quoted(values):
        return ", ".join("'" + v.replace("'", "''") + "'" for v in values)

    con.execute(f"""
    create or replace temp table sessions as
      select day, row_number() over (order by day) as sn
      from (select distinct trade_date as day from daily_prices where exchange = 'NSE');

    create or replace temp table worked as
    with fields as (
      select trade_date as day, exchange, series, symbol, isin as listed_isin, key as isin,
        close::double as close, prev_close::double as prev_close, volume::double as volume,
        turnover::double as turnover, trades::double as trades, delivery_qty::double as delivery
      from {source} where isin not like 'INF%'),
    nse as (select * from fields where exchange = 'NSE' and prev_close is not null
      and series in ({quoted(formulas["data"]["nse_series"])})),
    bse as (select * from fields where exchange = 'BSE' and prev_close <> 0
      and symbol not like '%#' and series in ({quoted(formulas["data"]["bse_groups"])})),
    stocks as (
      select 'common' as market, day, n.symbol, n.listed_isin, isin, n.close, n.prev_close,
        (n.close + b.close) / 2 as close_both, n.volume + b.volume as volume,
        n.turnover + b.turnover as turnover, n.trades + b.trades as trades,
        n.delivery + b.delivery as delivery
      from nse n join bse b using (day, isin)
      union all
      select 'nse_only', day, symbol, listed_isin, isin, close, prev_close, close, volume, turnover,
        trades, delivery from nse where isin not in (select isin from bse)
      union all
      select 'bse_only', day, symbol, listed_isin, isin, close, prev_close, close, volume, turnover,
        trades, delivery from bse where isin not in (select isin from nse)),
    starts as (select s.*{listed(f"{sql} as first_{n}" for n, (sql, _) in periods.items())}
      from sessions s),
    measured as (select *{listed(f"{sql} as {n}" for n, sql in daily.items())}
      from stocks join starts using (day)),
    averaged as (select *{listed(average_sql)}{listed(early)} from measured),
    columned as (select *{listed(f"{sql} as {n}" for n, sql in columns.items())} from averaged)
    select *{listed(history_sql)}{listed(late)} from columned;
    """)

    con.execute(f"create or replace temp table {table} "
                "(report varchar, market varchar, day date, isin varchar, symbol varchar)")
    for name, report in reports.items():
        top = (f"qualify row_number() over (partition by day, market "
               f"order by {report['order']}, isin) <= {int(report['top'])}"
               if report.get("top") else "")
        con.execute(f"insert into {table} select '{name}', market, day, listed_isin, symbol "
                    f"from worked where market in ({quoted(report['groups'])}) "
                    f"and ({report['rule']}) {top}")
