"""The daily command, against a pretend exchange."""

import shutil
from datetime import date

import pytest
from test_actions import pr_zip
from test_history import Exchange

from market_goblin import actions, backup, daily, db, download, history, metrics, prepare, reports

pytest.importorskip("duckdb")

MON, TUE, WED, THU = (date(2026, 12, d) for d in (21, 22, 23, 24))


@pytest.fixture
def go(tmp_path, monkeypatch):
    settings = {"database": tmp_path / "t.duckdb", "raw_folder": tmp_path / "raw",
                "backup_folder": tmp_path / "backups", "backups_to_keep": 2,
                "history_start": MON, "pause_seconds": 0}

    def run(today, *days, bse=b"Security Code,Ex Date,Purpose\n1,23 Dec 2026,Dividend\n",
            change=None):
        exchange = Exchange(*days)
        exchange.files |= {actions.nse_url(d): pr_zip(d) for d in days}
        exchange.files[actions.bse_url(MON, today)] = bse
        for url, answer in (change or {}).items():
            exchange.files[url] = answer
        monkeypatch.setattr(download.urllib.request, "urlopen", exchange.urlopen)
        return daily.run(settings, today, sleep=lambda seconds: None)

    # The pretend corporate action zips hold a file with too few columns to read.
    monkeypatch.setattr(prepare.action_files, "read_nse", lambda folder: [])
    run.folder, run.settings = tmp_path, settings
    run.reports = lambda: sorted(p.name for p in (tmp_path / "reports").glob("*"))
    return run


def test_does_everything(go, capsys):
    assert go(WED, MON, TUE, WED)
    out = capsys.readouterr().out
    assert out.count("\nok ") == 5 and "Finished." in out
    assert go.reports() == ["2026-12-21", "2026-12-22", "2026-12-23"]
    assert len(list((go.folder / "reports" / "2026-12-23").glob("*.csv"))) == 10   # 7 files, and 3 for ShrinkThenSurge
    log = (go.folder / "logs" / "2026-12-23.log").read_text(encoding="utf-8")
    assert "Daily run for 2026-12-23" in log and "Summary" in log


def test_next_day_does_only_what_is_new(go, capsys):
    go(TUE, MON, TUE)
    shutil.rmtree(go.folder / "reports" / "2026-12-21")
    capsys.readouterr()
    assert go(WED, MON, TUE, WED)
    assert "1 new days" in capsys.readouterr().out
    assert go.reports() == ["2026-12-22", "2026-12-23"]


def test_holiday_or_too_early_is_not_a_problem(go, capsys):
    assert go(THU, MON, TUE, WED)
    out = capsys.readouterr().out
    assert "nothing for today" in out and "newest 2026-12-23" in out
    # The files come out later the same evening.
    assert go(THU, MON, TUE, WED, THU)
    assert go.reports()[-1] == "2026-12-24"


def test_partly_published_day_waits(go, capsys):
    late = {download.sources(WED)["bse_delivery"]: 404}
    assert go(WED, MON, TUE, WED, change=late)
    assert "nothing for today" in capsys.readouterr().out
    assert go.reports()[-1] == "2026-12-22"


def test_an_older_gap_is_pointed_out(go, capsys):
    assert not go(WED, MON, TUE, WED, change={download.sources(TUE)["nse_delivery"]: 404})
    assert "CHECK   Download and load prices: 2 new days, newest 2026-12-23; still missing " \
           "2026-12-22" in capsys.readouterr().out
    assert go.reports()[-1] == "2026-12-23"


def test_blocked_download_still_reports_what_was_loaded(go, capsys):
    assert not go(WED, MON, TUE, change={download.sources(WED)["nse_prices"]: 403})
    out = capsys.readouterr().out
    assert "stopped at 2026-12-23" in out and "HTTP 403" in out
    assert go.reports()[-1] == "2026-12-22"


def test_refused_corporate_actions_do_not_stop_the_reports(go, capsys):
    assert not go(MON, MON, bse=403)
    assert "CHECK   Download corporate actions" in capsys.readouterr().out
    assert go.reports() == ["2026-12-21"]


def test_failure_names_the_step_and_a_second_run_catches_up(go, capsys, monkeypatch):
    go(MON, MON)

    def broken(*args, **kwargs):
        raise ValueError("something odd")

    with monkeypatch.context() as patch:
        patch.setattr(reports, "run", broken)
        assert not go(TUE, MON, TUE)
    out = capsys.readouterr().out
    assert "FAILED  Write the reports: ValueError: something odd" in out
    assert "Traceback" not in out
    assert "Traceback" in (go.folder / "logs" / "2026-12-22.log").read_text(encoding="utf-8")
    assert "ok      Back up" in out
    assert go(TUE, MON, TUE)
    assert go.reports() == ["2026-12-21", "2026-12-22"]


def test_nothing_loaded_stops_at_the_first_step(go, capsys):
    assert not go(MON, change={download.sources(MON)["nse_prices"]: 403})
    out = capsys.readouterr().out
    assert "FAILED  Download and load prices" in out and "== Back up ==" not in out


def test_backup_can_be_restored_and_old_ones_go(go):
    for day in (MON, TUE, WED):
        go(day, *[d for d in (MON, TUE, WED) if d <= day])
    kept = sorted(p.name for p in go.settings["backup_folder"].iterdir())
    assert kept == ["market_goblin_2026-12-22.duckdb", "market_goblin_2026-12-23.duckdb"]
    restored = go.folder / "restored.duckdb"
    shutil.copy(go.settings["backup_folder"] / kept[-1], restored)
    assert sorted(history.loaded_days(restored)) == [MON, TUE, WED]
    con = db.connect(restored)
    prepare.run(con, go.folder / "corporate_actions")
    assert metrics.fill(con) > 0


def test_backup_leaves_other_files_alone(go):
    go(MON, MON)
    other = go.settings["backup_folder"] / "my_copy.duckdb"
    other.write_text("mine")
    backup.run(go.settings["database"], go.settings["backup_folder"], 1, TUE)
    assert sorted(p.name for p in go.settings["backup_folder"].iterdir()) == [
        "market_goblin_2026-12-22.duckdb", "my_copy.duckdb"]
