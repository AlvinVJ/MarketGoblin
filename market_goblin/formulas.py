"""Work out which stocks each report selects, from formulas kept in a TOML file."""

import copy
import re
import tomllib
from pathlib import Path

from .config import ROOT
from .errors import LoadError
from .prepare import check_current

FOLDER = ROOT / "experiments"
REPORTS = ROOT / "reports"
GROUPS = ("common", "nse_only", "bse_only")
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


def report_names(folder: Path = REPORTS) -> list[str]:
    return sorted(p.stem for p in folder.glob("*.toml"))


def _read_report(name: str, folder: Path) -> dict:
    report = _read(name, folder)
    known = {"title", "file", "groups", "rule", "order", "top", "columns", "list_all"}
    missing = {"title", "groups", "rule", "columns"} - set(report)
    if missing or set(report) - known:
        problem = (f"needs {', '.join(sorted(missing))}" if missing else
                   f"has unknown settings: {', '.join(sorted(set(report) - known))}")
        raise LoadError(f"reports/{name}.toml {problem}")
    if not report["groups"] or set(report["groups"]) - set(GROUPS):
        raise LoadError(f"reports/{name}.toml: groups can be {', '.join(GROUPS)}")
    if report.get("top") and not report.get("order"):
        raise LoadError(f"reports/{name}.toml: top needs an order")
    return report


def load(name: str, folder: Path = FOLDER, reports: Path = REPORTS) -> tuple[dict, list[str]]:
    """Return (the baseline with the experiment's changes, what changed).

    "agreed" also takes its report rules from the files in reports/.
    """
    formulas = _read("baseline", folder)
    if name == "baseline":
        return formulas, []
    changes: list[str] = []

    def merge(old: dict, new: dict, where: str) -> None:
        for key, value in new.items():
            here = f"{where}{key}"
            if isinstance(value, dict):
                if key not in old and where not in ("reports.", "watch."):
                    raise LoadError(f"{name}.toml: there is no section [{here}] in the baseline")
                merge(old.setdefault(key, {}), value, here + ".")
            elif old.get(key) != value:
                changes.append(here if key in old else f"{here} (new)")
                old[key] = value

    merge(formulas, copy.deepcopy(_read(name, folder)), "")
    if name == "agreed":
        for report in report_names(reports):
            new = _read_report(report, reports)
            old = formulas["reports"].get(report, {})
            changes += [f"reports.{report}.{key}" for key in ("groups", "rule", "top")
                        if old.get(key) != new.get(key)]
            formulas["reports"][report] = new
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
    window = (f" over (partition by isin order by sn "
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
        return ("(select p.*, coalesce(s.stock, p.isin) as key, close as published_close "
                "from daily_prices p left join stocks s using (isin))")
    return "(select *, isin as key, close as published_close from daily_prices)"


def _quoted(values: list[str]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in values) or "null"


def _stocks_same_day(data: dict) -> str:
    """The old app's groups: common means a row on both exchanges that day."""
    return f"""nse as (select * from fields where exchange = 'NSE' and prev_close is not null
      and series in ({_quoted(data["nse_series"])})),
    bse as (select * from fields where exchange = 'BSE' and prev_close <> 0
      and symbol not like '%#' and series in ({_quoted(data["bse_groups"])})),
    stocks as (
      select 'common' as market, day, n.symbol, n.listed_isin, isin, n.close, n.prev_close,
        (n.close + b.close) / 2 as close_both, n.volume + b.volume as volume,
        n.turnover + b.turnover as turnover, n.trades + b.trades as trades,
        n.delivery + b.delivery as delivery, false as restricted
      from nse n join bse b using (day, isin)
      union all
      select 'nse_only', day, symbol, listed_isin, isin, close, prev_close, close, volume,
        turnover, trades, delivery, false from nse where isin not in (select isin from bse)
      union all
      select 'bse_only', day, symbol, listed_isin, isin, close, prev_close, close, volume,
        turnover, trades, delivery, false from bse where isin not in (select isin from nse))"""


def _stocks_by_listing(data: dict) -> str:
    """Common means listed on both: seen on each, in any series, in the past 3 months.

    A day traded on one exchange only still counts, with that exchange's figures.
    A day is left out if either exchange has no previous close: the stock is newly listed.
    """
    return f"""shares as (select * from fields where substr(listed_isin, 8, 2) = '01'),
    allowed as (
      select *, (exchange = 'NSE' and series in ({_quoted(data["nse_restricted"])}))
        or (exchange = 'BSE' and series in ({_quoted(data["bse_restricted"])})) as held
      from shares where (
        (exchange = 'NSE' and series in ({_quoted(data["nse_series"])}))
        or (exchange = 'BSE' and symbol not like '%#'
            and series in ({_quoted(data["bse_groups"])})))),
    traded as (
      select day, exchange, isin, arg_max(symbol, volume) as symbol,
        arg_max(listed_isin, volume) as listed_isin, arg_max(close, volume) as close,
        arg_max(prev_close, volume) as prev_close,
        arg_max(published_close, volume) as published_close, sum(volume) as volume,
        bool_or(coalesce(prev_close, 0) = 0) as new_listing,
        sum(turnover) as turnover, sum(trades) as trades, bool_or(held) as restricted,
        case when bool_or(delivery is null and not held) then null
          else sum(coalesce(delivery, volume)) end as delivery
      from allowed group by day, exchange, isin),
    either as (
      select coalesce(n.day, b.day) as day, coalesce(n.isin, b.isin) as isin,
        coalesce(n.symbol, b.symbol) as symbol,
        coalesce(n.listed_isin, b.listed_isin) as listed_isin,
        coalesce(n.close, b.close) as close, coalesce(n.prev_close, b.prev_close) as prev_close,
        coalesce(n.published_close, b.published_close) as published_close,
        (coalesce(n.close, b.close) + coalesce(b.close, n.close)) / 2 as close_both,
        coalesce(n.volume, 0) + coalesce(b.volume, 0) as volume,
        coalesce(n.turnover, 0) + coalesce(b.turnover, 0) as turnover,
        coalesce(n.trades, 0) + coalesce(b.trades, 0) as trades,
        case when n.isin is null then b.delivery when b.isin is null then n.delivery
          else n.delivery + b.delivery end as delivery,
        coalesce(n.restricted, false) or coalesce(b.restricted, false) as restricted
      from (select * from traded where exchange = 'NSE') n
      full join (select * from traded where exchange = 'BSE') b
        on n.day = b.day and n.isin = b.isin
      where not coalesce(n.new_listing, false) and not coalesce(b.new_listing, false)),
    seen as (select exchange, isin, day, max(code) as code, max(symbol) as symbol
      from shares group by exchange, isin, day),
    listed as (
      select e.*, n.day >= e.day - interval 3 month as on_nse,
        b.day >= e.day - interval 3 month as on_bse,
        n.code as nse_symbol, b.code as bse_code, b.symbol as bse_name
      from either e
      asof left join (select * from seen where exchange = 'NSE') n
        on n.isin = e.isin and n.day <= e.day
      asof left join (select * from seen where exchange = 'BSE') b
        on b.isin = e.isin and b.day <= e.day),
    stocks as (
      select case when on_nse and on_bse then 'common' when on_nse then 'nse_only'
        else 'bse_only' end as market,
        * exclude (on_nse, on_bse, nse_symbol, bse_code, bse_name),
        case when on_nse then nse_symbol end as nse_symbol,
        case when on_bse then bse_code end as bse_code,
        case when on_bse then bse_name end as bse_name
      from listed)"""


def _stocks(data: dict) -> str:
    kinds = {"same day": _stocks_same_day, "listing": _stocks_by_listing}
    if data["groups"] not in kinds:
        raise LoadError(f"[data] groups must be one of: {', '.join(kinds)}")
    return kinds[data["groups"]](data)


def _sessions(where: str, text) -> int:
    match = re.fullmatch(r"(\d+) sessions?", str(text))
    if not match or int(match[1]) < 1:
        raise LoadError(f'[{where}] watch_window must be a number of sessions, like "10 sessions"')
    return int(match[1])


WATCH_KEYS = {"trigger", "watch_window", "rule", "needs_history"}


def _watch(con, name: str, watch: dict, periods: dict) -> None:
    """Add one named watchlist's columns to `worked`.

    A stock is *triggered* on a day when `trigger` is true (and, if `needs_history` names a
    period, the stock has data back to the start of that period). It is then watched for
    `watch_window` sessions, not counting the trigger day. A newer trigger replaces the one being
    watched. The stock is *flagged* on the first day in the window when `rule` is true, and not
    again for that trigger.

    Columns added, all starting with the watchlist's name: _trigger, _day and _close (the trigger
    being watched), _sessions (sessions since it) and _flag.
    """
    where = f"watch.{name}"
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise LoadError(f"[{where}]: a watchlist name uses lowercase letters, digits and _")
    if not {"trigger", "watch_window", "rule"} <= set(watch) <= WATCH_KEYS:
        raise LoadError(f"[{where}] needs trigger, watch_window and rule, and may have "
                        "needs_history")
    span = _sessions(where, watch["watch_window"])
    needs = watch.get("needs_history")
    if needs is not None and needs not in periods:
        raise LoadError(f"[{where}] needs_history names {needs}, which is not in [periods]")
    have = {row[0] for row in con.execute("describe worked").fetchall()}
    mine = [f"{name}_{part}" for part in ("trigger", "day", "close", "sessions", "flag")]
    clash = [c for c in mine + [f"{name}_{h}" for h in ("sn", "ok", "before")] if c in have]
    if clash:
        raise LoadError(f"[{where}]: {', '.join(clash)} already exists as a column")
    t, d, c, n, f = mine
    sn, ok, before = f"{name}_sn", f"{name}_ok", f"{name}_before"
    after = f"partition by isin order by sn range between {span} preceding and 1 preceding"
    # a full window of history is needed, or almost any day would be its highest
    enough = (f"min(sn) over (partition by isin order by sn rows between unbounded preceding "
              f"and current row) <= first_{needs}") if needs else "true"
    con.execute(f"""
    create or replace temp table watched as
    with a as (
      select *, coalesce(({enough}) and ({watch["trigger"]}), false) as {t} from worked),
    b as (
      select *, max(case when {t} then sn end) over ({after}) as {sn},
        arg_max(day, sn) filter (where {t}) over ({after}) as {d},
        arg_max(close, sn) filter (where {t}) over ({after}) as {c}
      from a),
    c as (
      -- a trigger day only restarts the watch; it is not checked itself
      select *, {sn} is not null and not {t}
        and coalesce({watch["rule"]}, false) as {ok} from b),
    d as (
      select *, max(case when {ok} then {sn} end) over ({after}) as {before} from c)
    select * exclude ({sn}, {ok}, {before}) replace (
        case when not {t} then {d} end as {d}, case when not {t} then {c} end as {c}),
      case when not {t} then sn - {sn} end as {n},
      {ok} and ({before} is null or {before} < {sn}) as {f}
    from d""")
    con.execute("drop table worked")
    con.execute("alter table watched rename to worked")


def build(con, formulas: dict, table: str, extra: tuple = ()) -> None:
    """Create `table`: one row per selected stock, report and day.

    Every figure behind it is left in the temporary table `worked`. `extra` names period
    averages to work out even if no formula uses them.
    """
    source = _source(con, formulas["data"])
    periods = {n: _first_session(n, t) for n, t in formulas["periods"].items()}
    daily, averages = formulas["daily"], formulas["averages"]
    columns, history = formulas["columns"], formulas["history"]
    reports = formulas["reports"]

    used = set(extra)
    for text in [formulas["every_report"]["rule"], *(w.get(k, "") for w in formulas.get("watch", {}).values() for k in ("trigger", "rule")),
                 *columns.values(), *(calc for calc, _ in history.values()),
                 *(r[k] for r in reports.values() for k in ("rule", "order") if k in r),
                 *(sql for r in reports.values() for sql in r.get("columns", {}).values())]:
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

    con.execute(f"""
    create or replace temp table sessions as
      select day, row_number() over (order by day) as sn
      from (select distinct trade_date as day from daily_prices where exchange = 'NSE');

    create or replace temp table worked as
    with fields as (
      select trade_date as day, exchange, series, symbol, isin as listed_isin, key as isin,
        close::double as close, prev_close::double as prev_close, volume::double as volume,
        turnover::double as turnover, trades::double as trades,
        delivery_qty::double as delivery, published_close::double as published_close, code
      from {source} where isin not like 'INF%'),
    {_stocks(formulas['data'])},
    starts as (select s.*{listed(f"{sql} as first_{n}" for n, (sql, _) in periods.items())}
      from sessions s),
    measured as (select *{listed(f"{sql} as {n}" for n, sql in daily.items())}
      from stocks join starts using (day)),
    averaged as (select *{listed(average_sql)}{listed(early)} from measured),
    columned as (select *{listed(f"{sql} as {n}" for n, sql in columns.items())} from averaged)
    select *{listed(history_sql)}{listed(late)} from columned;
    """)
    for name, watch in formulas.get("watch", {}).items():
        _watch(con, name, watch, periods)

    con.execute(f"create or replace temp table {table} "
                "(report varchar, market varchar, day date, isin varchar, symbol varchar)")
    for name, report in reports.items():
        if report.get("list_all"):
            continue  # a full list selects nothing, so there is nothing to compare
        top = (f"qualify row_number() over (partition by day, market "
               f"order by {report['order']}, isin) <= {int(report['top'])}"
               if report.get("top") else "")
        con.execute(f"insert into {table} select '{name}', market, day, listed_isin, symbol "
                    f"from worked where market in ({_quoted(report['groups'])}) "
                    f"and ({formulas['every_report']['rule']}) "
                    f"and ({report['rule']}) {top}")
