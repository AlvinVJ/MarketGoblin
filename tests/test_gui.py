"""The page with buttons: its server, with pretend commands."""

import json
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from market_goblin import gui

pytest.importorskip("duckdb")
DAY = "2026-12-23"


@pytest.fixture
def page(tmp_path):
    """The server, with `page.does[command]` as the Python each command runs."""
    does, ran, opened = {}, [], []

    def command(*words):
        ran.append(words)
        return [sys.executable, "-u", "-c", does.get(words[0], "print('done')")]

    app = gui.App({"database": tmp_path / "t.duckdb"}, command, opened.append)
    server = gui.Server(0, app)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    def ask(path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(server.address + path, data,
                                         {"X-Token": server.token, **headers})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def finish():
        for _ in range(200):
            now = json.loads(ask("status?seen=0&number=-1")[1])
            if now["state"] != "running":
                return now
            time.sleep(0.05)
        raise AssertionError("still running")

    ask.does, ask.ran, ask.opened, ask.finish = does, ran, opened, finish
    ask.server, ask.app, ask.folder = server, app, tmp_path
    yield ask
    app.stop()
    server.shutdown()
    thread.join()
    server.server_close()


def report(page, name="VolumeSpike_2026-12-23_NSE_BSE_COMMON.csv"):
    path = page.folder / "reports" / DAY / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("Symbol,Close\nAAA,10\nBBB,\n", encoding="utf-8-sig")
    return path


def test_update_runs_daily_and_shows_what_it_prints(page):
    page.does["daily"] = "print('== Back up =='); print('ok  Back up: ₹')"
    assert page("daily", {})[0] == 200
    now = page.finish()
    assert (now["state"], now["lines"]) == ("ok", ["== Back up ==", "ok  Back up: ₹"])
    assert page.ran == [("daily",)]


def test_a_failure_shows(page):
    page.does["daily"] = "print('oh no'); raise SystemExit(1)"
    page("daily", {})
    assert page.finish()["state"] == "failed"


def test_one_job_at_a_time_and_stop(page):
    page.does["daily"] = "import time; print('hi'); time.sleep(60)"
    page("daily", {})
    status, text = page("report", {"day": DAY})
    assert status == 400 and "already running" in text
    page("stop", {})
    assert page.finish()["state"] == "stopped"
    # A new job straight after is not disturbed by the old one.
    page.does["daily"] = "print('again')"
    page("daily", {})
    assert page.finish()["lines"] == ["again"]


def test_report_works_out_figures_first_if_needed(page):
    mark = page.folder / "prepared"
    page.does["prepare"] = f"open({str(mark)!r}, 'w')"
    page.does["report"] = (f"import os, sys\nif not os.path.exists({str(mark)!r}): "
                           f"sys.exit('Failed: {gui.NEEDS_PREPARE}')")
    page("report", {"day": DAY})
    assert page.finish()["state"] == "ok"
    assert page.ran == [("report", "all", DAY), ("prepare",), ("report", "all", DAY)]


def test_the_prepare_button_runs_prepare(page):
    page.does["prepare"] = "print('Worked out 5 rows of daily figures.')"
    assert page("prepare", {})[0] == 200
    now = page.finish()
    assert (now["name"], now["state"], now["lines"]) == (
        "prepare", "ok", ["Worked out 5 rows of daily figures."])
    assert page.ran == [("prepare",)]


def test_prepare_waits_for_a_running_job(page):
    page.does["daily"] = "import time; time.sleep(30)"
    page("daily", {})
    status, body = page("prepare", {})
    assert status == 400 and "already running" in body
    page("stop", {})


def test_the_page_has_the_advanced_switch_and_prepare_button(page):
    status, html = page("", None)
    assert 'id="advanced"' in html and "View advanced features" in html
    assert 'id="tools" hidden' in html and 'id="prepare"' in html


def test_list_view_and_open_reports(page):
    path = report(page)
    file, = json.loads(page(f"files?day={DAY}")[1])
    assert file == {"file": path.name, "title": "Volume Spike", "group": "NSE and BSE", "stocks": 2}
    table = json.loads(page(f"table?day={DAY}&file={path.name}")[1])
    assert table == {"headings": ["Symbol", "Close"], "rows": [["AAA", "10"], ["BBB", ""]]}
    page("open", {"day": DAY, "file": path.name})
    page("open", {"day": DAY})
    assert page.opened == [path, path.parent]


def test_only_listed_reports_can_be_opened(page):
    report(page)
    (page.folder / "secret.txt").write_text("no")
    for day, file in ((DAY, "../../secret.txt"), ("../..", "secret.txt")):
        assert page("open", {"day": day, "file": file})[0] == 400
        assert page(f"table?day={day}&file={file}")[0] == 400
    assert page.opened == []


def test_other_web_pages_cannot_use_it(page):
    assert page("daily", {}, **{"X-Token": "guess"})[0] == 403
    assert page("status?seen=0&number=0", **{"X-Token": ""})[0] == 403
    assert page("", Host="evil.example")[0] == 403
    assert page.ran == []


def test_look_up_a_stock(page):
    page.does["show"] = "print('RELIANCE on')"
    assert "RELIANCE on" in page("show", {"symbol": " reliance ", "day": DAY})[1]
    assert page.ran == [("show", "RELIANCE", DAY)]
    assert page("show", {"symbol": "--help"})[0] == 400


def test_opening_twice_uses_the_same_page(page):
    seen = []
    gui.run({}, page.server.server_port, seen.append)
    assert seen == [page.server.address]


def test_stops_by_itself_once_the_page_is_closed(page, monkeypatch):
    monkeypatch.setattr(gui, "IDLE_MINUTES", 0.0005)
    page.server.watch(tick=0.01)  # returns only when it has stopped the server
