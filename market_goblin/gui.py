"""A small page in the browser that runs the commands with buttons.

The server only answers this computer. Each button starts the same command you would type, as
its own process, so the page keeps working while it runs.
"""

import csv
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import formulas, history, metrics, reports
from .config import ROOT
from .errors import LoadError

PORT = 8756
IDLE_MINUTES = 30  # stop by itself this long after the page was closed
GROUPS = {"common": "NSE and BSE", "nse_only": "NSE only", "bse_only": "BSE only"}
NEEDS_PREPARE = "Run: python -m market_goblin prepare"


class Busy(LoadError):
    """Something is already running."""


def _command(*words: str) -> list[str]:
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":  # it cannot print
        python = python.with_name("python.exe")
    return [str(python), "-u", "-m", "market_goblin", *words]


def _start(command: list[str]) -> subprocess.Popen:
    return subprocess.Popen(
        command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class App:
    """What the page can see and do."""

    def __init__(self, settings: dict, command=_command, opener=None):
        self.settings, self.command = settings, command
        self.opener = opener or open_file
        self.lock = threading.RLock()  # one thing uses the database at a time
        self.name, self.state, self.lines = "", "idle", []
        self.process, self.number = None, 0
        self.days: list[date] = []
        self.problem = ""
        self.stale = True

    # What is loaded

    def refresh(self) -> None:
        with self.lock:
            if self.state == "running" or not self.stale:
                return
            try:
                self.days = sorted(history.loaded_days(self.settings["database"]), reverse=True)
                self.problem, self.stale = "", False
            except Exception as error:  # most likely another program has the database open
                self.problem = str(error).splitlines()[0]

    def status(self, seen: int, number: int) -> dict:
        self.refresh()
        with self.lock:
            if number != self.number:
                seen = 0  # another job has started since the page last asked
            return {"name": self.name, "state": self.state, "number": self.number,
                    "from": seen, "lines": self.lines[seen:], "problem": self.problem,
                    "days": [str(d) for d in self.days], "today": str(date.today())}

    # Running commands

    def run(self, name: str, *words: str) -> None:
        with self.lock:
            if self.state == "running":
                raise Busy("Something is already running. Wait for it to finish.")
            self.name, self.state, self.lines = name, "running", []
            self.number += 1
            self.process = None
            job = (self.number, self.lines)
        threading.Thread(target=self._work, args=(job, words), daemon=True).start()

    def _work(self, job: tuple, words: tuple) -> None:
        number, lines = job
        try:
            good = self._one(job, words)
            if not good and any(NEEDS_PREPARE in line for line in lines):
                lines.append("Working out the figures first.")
                good = self._one(job, ("prepare",)) and self._one(job, words)
        except Exception as error:
            lines.append(f"Failed: {error}")
            good = False
        with self.lock:
            self.stale = True
            if number == self.number and self.state == "running":
                self.state, self.process = "ok" if good else "failed", None

    def _one(self, job: tuple, words: tuple) -> bool:
        number, lines = job
        with self.lock:
            if number != self.number or self.state != "running":
                return False
            process = self.process = _start(self.command(*words))
        for line in process.stdout:
            lines.append(line.rstrip())
        return process.wait() == 0

    def stop(self) -> None:
        """Safe at any point: a day is loaded completely or not at all."""
        with self.lock:
            if self.state == "running":
                self.state = "stopped"
                self.lines.append("Stopped.")
                if self.process:
                    self.process.terminate()
                    self.process.wait(30)  # until it has let go of the database
                    self.process = None
                self.stale = True

    def show(self, symbol: str, day: str) -> str:
        symbol = symbol.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9&.*_-]*", symbol):
            raise LoadError("Type an NSE or BSE symbol, such as RELIANCE.")
        with self.lock:
            if self.state == "running":
                raise Busy("Wait for the current job to finish.")
            words = ["show", symbol] + ([str(date.fromisoformat(day))] if day else [])
            process = _start(self.command(*words))
            text, _ = process.communicate(timeout=60)
        return text.replace("Failed: ", "").replace(NEEDS_PREPARE, "Press Update now.")

    # Report files

    def folder(self, day: str) -> Path:
        return self.settings["database"].parent / "reports" / str(date.fromisoformat(day))

    def files(self, day: str) -> list[dict]:
        rules = formulas.load(metrics.RULES)[0]["reports"]
        found = []
        for name in formulas.report_names():
            for group in rules[name]["groups"]:
                file = f"{rules[name].get('file', name)}_{day}_{reports.SUFFIXES[group]}.csv"
                path = self.folder(day) / file
                if path.is_file():
                    with path.open(encoding="utf-8-sig", newline="") as handle:
                        count = max(sum(1 for _ in csv.reader(handle)) - 1, 0)
                    found.append({"file": file, "title": rules[name]["title"],
                                  "group": GROUPS[group], "stocks": count})
        return found

    def path(self, day: str, file: str) -> Path:
        """Only files the page lists can be opened."""
        if file not in {f["file"] for f in self.files(day)}:
            raise LoadError("That report is not there any more.")
        return self.folder(day) / file

    def table(self, day: str, file: str) -> dict:
        with self.path(day, file).open(encoding="utf-8-sig", newline="") as handle:
            headings, *rows = csv.reader(handle)
        return {"headings": headings, "rows": rows}

    def open(self, day: str, file: str) -> None:
        path = self.path(day, file) if file else self.folder(day)
        if not path.exists():
            raise LoadError("There are no reports for that day yet.")
        self.opener(path)


def open_file(path: Path) -> None:
    """Open a file or folder with whatever this computer uses for it."""
    if os.name == "nt":
        os.startfile(path)
        return
    try:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise LoadError(f"Could not open it. It is at {path}")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this setting would let two copies share the port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, port: int, app: App):
        super().__init__(("127.0.0.1", port), Handler)
        self.app, self.token, self.quiet = app, secrets.token_urlsafe(24), 0
        self.address = f"http://127.0.0.1:{self.server_port}/"

    def handle_error(self, request, client_address):
        pass  # the browser closed the connection early

    def watch(self, tick: float = 5.0) -> None:
        """Stop when the page has been closed for a while and nothing is running.

        Counts ticks, not clock time, so a computer waking from sleep does not stop it.
        """
        while self.quiet * tick < IDLE_MINUTES * 60:
            time.sleep(tick)
            self.quiet = 0 if self.app.state == "running" else self.quiet + 1
        self.shutdown()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, kind: str = "application/json", status: int = 200) -> None:
        data = body if isinstance(body, bytes) else (
            body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind + ("" if kind.startswith("image") else "; charset=utf-8"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def answer(self, work) -> None:
        # A web page elsewhere must not be able to reach this through the browser.
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",
                                            f"localhost:{self.server.server_port}"):
            return self.send({"error": "Not allowed"}, status=403)
        try:
            work()
        except (LoadError, ValueError, KeyError) as error:
            self.send({"error": str(error)}, status=400)
        except ConnectionError:
            pass
        except Exception as error:
            self.send({"error": f"{type(error).__name__}: {error}"}, status=500)

    def allowed(self) -> bool:
        if secrets.compare_digest(self.headers.get("X-Token") or "", self.server.token):
            self.server.quiet = 0
            return True
        self.send({"error": "This page is out of date. Reload it."}, status=403)
        return False

    def do_GET(self):
        self.answer(self.get)

    def do_POST(self):
        self.answer(self.post)

    def get(self) -> None:
        address = urlsplit(self.path)
        value = {k: v[0] for k, v in parse_qs(address.query).items()}
        app, here = self.server.app, Path(__file__).parent
        if address.path == "/":
            page = (here / "gui.html").read_text(encoding="utf-8")
            return self.send(page.replace("{{token}}", self.server.token), "text/html")
        if address.path == "/icon.svg":
            return self.send((here / "icon.svg").read_bytes(), "image/svg+xml")
        if address.path == "/ping":
            return self.send({"market-goblin": str(ROOT)})
        if not self.allowed():
            return
        if address.path == "/status":
            return self.send(app.status(int(value["seen"]), int(value["number"])))
        if address.path == "/files":
            return self.send(app.files(value["day"]))
        if address.path == "/table":
            return self.send(app.table(value["day"], value["file"]))
        self.send({"error": "Not found"}, status=404)

    def post(self) -> None:
        if not self.allowed():
            return
        value = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
        app, result = self.server.app, {}
        if self.path == "/daily":
            app.run("daily", "daily")
        elif self.path == "/prepare":
            app.run("prepare", "prepare")
        elif self.path == "/report":
            app.run("report", "report", "all", str(date.fromisoformat(value["day"])))
        elif self.path == "/stop":
            app.stop()
        elif self.path == "/show":
            result = {"text": app.show(value["symbol"], value.get("day", ""))}
        elif self.path == "/open":
            app.open(value["day"], value.get("file", ""))
        elif self.path == "/quit":
            app.stop()
            self.send({})  # before the program ends
            threading.Thread(target=self.server.shutdown).start()
            return
        else:
            return self.send({"error": "Not found"}, status=404)
        self.send(result)


def _already_open(port: int) -> bool:
    """Is this same project's page already running?"""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                f"http://127.0.0.1:{port}/ping", timeout=2) as answer:
            return json.load(answer) == {"market-goblin": str(ROOT)}
    except (OSError, ValueError):
        return False


def run(settings: dict, port: int = PORT, browser=webbrowser.open) -> None:
    if _already_open(port):
        browser(f"http://127.0.0.1:{port}/")
        return
    app = App(settings)
    try:
        server = Server(port, app)
    except OSError:  # something else uses that port
        server = Server(0, app)
    threading.Thread(target=server.watch, daemon=True).start()
    print(f"market-goblin is open in your browser: {server.address}\n"
          "Keep this running while you use it. Press Quit on the page when you are done.")
    browser(server.address)
    try:
        server.serve_forever()
    finally:
        app.stop()
        server.server_close()
