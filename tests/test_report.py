"""/doctor report: what is wrong on somebody's PC, with the names taken out,
locked, handed to GitHub's page, and opened again by the workflow there. Every
name is made up, and GitHub is one of the test's own."""
from __future__ import annotations

import http.server
import importlib.util
import json
import threading
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import pytest

from automatu import commands, doctor, report, servers, settings, setup

ROOT = Path(__file__).resolve().parents[1]
FOUND = [("database", True, "answers"), ("notex", False, "it does not answer"), ("ragx", None, "stopped"), ("Harbour Plan", False, "its canvas Lighthouse is gone")]
NAMES = {"Mira": "<you>", "MIRA-PC": "<this PC>", "Harbour Plan": "", "Lighthouse": "", "Ship": ""}
PUBLIC, PRIVATE = report.new_keys()


def script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / ".github" / "reports" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC with logs and names of the test's own, and a browser that only notes what it was to open."""
    (tmp_path / "logs").mkdir()
    pages = []
    monkeypatch.setattr(settings, "home", lambda: tmp_path)
    monkeypatch.setattr(servers, "log", lambda id: tmp_path / "logs" / f"{id}.log")
    monkeypatch.setattr(setup, "parts", lambda: [setup.Part("gitx", 1, lambda: (True, "1.0.0")), setup.Part("node.js", 1, lambda: 1 / 0)])
    monkeypatch.setattr(report, "_names_here", lambda: dict(NAMES))
    monkeypatch.setattr(report, "key", lambda: report._bytes(PUBLIC))
    monkeypatch.setattr(report.webbrowser, "open", lambda page: pages.append(page) or True)
    monkeypatch.setattr(doctor, "checks", lambda: iter(FOUND))
    monkeypatch.setattr(report, "_read", lambda f: pytest.fail("nobody asked to read it"))
    return SimpleNamespace(pages=pages, reports=tmp_path / "reports", say=lambda id, text: (tmp_path / "logs" / f"{id}.log").write_text(text, encoding="utf-8"))


class Told:
    def __init__(self, *answers):
        self.answers, self.lines, self.asked = list(answers), {}, []

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, text)

    def ask(self, question, other=None):
        self.asked.append((question, other))
        return self.answers.pop(0)

    def screen(self):
        return ["> /start all", "studio did not start: Mira has no D:\\Mira files\\studio"]


def sent(page: str) -> tuple[str, str, str]:
    """A page's title and body, and the report locked in it."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(page).query)
    title, body = q["title"][0], q["body"][0]
    return title, body, body.split(f"```{report.MARK}\n")[1].split("\n```")[0]


# ------------------------------------------------------------------ the lock

def test_only_the_key_that_goes_with_it_opens_a_report():
    locked = report.lock("the words", report._bytes(PUBLIC))
    assert report.unlock(locked, PRIVATE) == "the words" and "words" not in locked
    assert locked != report.lock("the words", report._bytes(PUBLIC)), "no two are the same"
    assert urllib.parse.quote(locked, safe="") == locked, "it takes no more room in a link than it is long"
    other = report.new_keys()[1]
    middle = len(locked) // 2
    changed = locked[:middle] + ("A" if locked[middle] != "A" else "B") + locked[middle + 1:]
    for bad, key in ((locked, other), (changed, PRIVATE), (locked[:-9], PRIVATE), ("1.AAAA", PRIVATE), ("", PRIVATE), ("2" + locked[1:], PRIVATE)):
        with pytest.raises(report.NotOurs):
            report.unlock(bad, key)


def test_the_key_that_comes_with_automatu_is_one_that_locks():
    key = report.key()
    assert key and len(key) == 32 and len(report.lock("the words", key)) > 60


def test_a_small_report_that_unpacks_to_a_huge_one_is_not_opened():
    bomb = report.lock("0" * (report.LARGEST * 20), report._bytes(PUBLIC))
    assert len(bomb) < 20_000
    with pytest.raises(report.NotOurs, match="larger"):
        report.unlock(bomb, PRIVATE)


# ------------------------------------------------------------------ the names

def test_names_folders_addresses_and_secrets_are_taken_out():
    at, secret = "@", "s3cret" + "Word99"
    said = "\n".join([
        "could not open D:\\Work of Mira\\Quiet Bay\\plan one.txt",
        "File \"C:\\Users" + "\\mira\\Quiet Bay\\a.py\", line 3, in go",
        "GET /api/map?repo=D%3A%2FWork%2FQuiet%20Bay HTTP/1.1 500",
        "opened /home/mira/quiet things/x and //server/none",
        "at \\\\big-server\\Quiet Bay\\y",
        "'Quiet Bay' was not found, nor Lighthouse, nor the lighthouse keeper, nor a Shipment",
        "sign in as MIRA on mira-pc from 10.20.30.40",
        f"mail to someone{at}" + "personal-mail.io or +91 98765 " + "43210",
        f"postgresql://app:{secret}{at}127.0.0.1:5433/automatu",
        f"password={secret} and token: \"{secret}\"",
        "Authorization: Bearer " + "abcdefghij" * 4,
        "key " + "sk-" + "proj-" + "A1b2C3d4E5" * 5,
        "read My Letter to Ann.docx and 'Holiday in Rome.pdf'",
        "origin https://github.com/mira-writes/quiet-bay.git",
        "node \"C:\\Tools\\GitX\\server.js\" --port 7771 --data-dir D:\\Quiet Bay\\data --origin http://127.0.0.1:7075",
    ])
    got = report.cleaner(said, names=NAMES, programs=[("<GitX>", "C:\\Tools\\GitX")])(said)
    for gone in ("mira", "quiet", "work of", "plan one", "big-server", "lighthouse,", "10.20", "personal-mail", "98765", secret.lower(), "abcdefghij", "a1b2c3", "ann", "rome", "d:"):
        assert gone not in got.lower(), f"{gone!r} is still in it:\n{got}"
    for stays in ("could not open <path>", "\", line 3, in go", "GET /api/map?<left out> HTTP/1.1 500", "nor the lighthouse keeper, nor a Shipment", "<you> on <this PC> from <address>",
                  "127.0.0.1:5433/automatu", "github.com/<name>", "<GitX>", "server.js", "--port 7771 --data-dir <path> --origin http://127.0.0.1:7075"):
        assert stays in got, f"{stays!r} is gone:\n{got}"
    lines = got.split("\n")
    assert lines[5].split("'")[1].startswith("<name "), "a folder's name is taken out where it stands alone too"


def test_the_same_name_is_the_same_all_through_and_programs_keep_theirs():
    said = "Harbour Plan and Ship, then harbour-plan and Ship again; GitX, AutomatU and python"
    got = report.cleaner(said, names={**NAMES, "GitX": "", "python": ""}, programs=[])(said)
    ship, plan = got.split(" and ")[1].split(",")[0], got.split(" and ")[0]
    assert got == f"{plan} and {ship}, then {plan} and {ship} again; GitX, AutomatU and python" and ship != plan


def test_a_line_the_security_wall_still_objects_to_is_left_out_whole(monkeypatch):
    from automatu import security_wall
    monkeypatch.setattr(security_wall, "scan_text", lambda text, where: ["found"] if "odd" in text else [])
    assert report.cleaner("", names={}, programs=[])("one\nodd two\nthree") == "one\n<a line left out>\nthree"


# ------------------------------------------------------------------ what is in it

def test_a_log_gives_what_went_wrong_and_what_is_new_and_nothing_twice(pc):
    pc.say("automatu", "\n".join(["ERROR: it broke early", *(f'INFO: 127.0.0.1:{n} - "GET / HTTP/1.1" 200 OK' for n in range(50)),
                                   *(f"tick {n}" for n in range(50)), *(f"{w} day" for w in ("one", "two", "three", "four"))]))
    lines = report._log_lines("automatu")
    assert lines == ["ERROR: it broke early", "tick 49  (said 50 times)", "one day", "two day", "three day", "four day"]
    assert report._telling(lines, 3) == ["ERROR: it broke early", "three day", "four day"]
    assert report._telling(["error a", "error b", "c"], 2) == ["error b", "c"] and report._telling(["error a", "error b"], 1) == ["error b"]
    assert report._telling(lines, 0) == [] and report._telling(lines, 99) == lines
    assert report._log_lines("gitx") == [], "one that has no log has no lines"


def test_a_line_broken_by_a_narrow_window_is_one_again(pc):
    pc.say("automatu", "[10:00] ERROR    it could not      server.py:12\n" + " " * 20 + "be reached\nnext\n")
    assert report._log_lines("automatu") == ["[10:00] ERROR    it could not      server.py:12 be reached", "next"]


def test_however_long_the_logs_the_link_is_not_too_long(pc):
    import random
    some = random.Random(4)
    for s in servers.SERVERS:
        pc.say(s.id, "\n".join("error " + "".join(some.choice("abcdefghijklmnopqrstuvwxyz ") for _ in range(120)) for _ in range(900)))
    text = report.compose(FOUND, "it stopped", ["on the screen"], report._bytes(PUBLIC))
    page = report.link(*report.in_public(FOUND), text, report._bytes(PUBLIC))
    assert report.LONGEST_LINK * 0.8 < len(page) <= report.LONGEST_LINK
    assert text.count("FROM THE LOG OF") == len(servers.SERVERS)
    parts = {p.split("\n")[0]: p.count("\n") for p in text.split("FROM THE LOG OF ")[1:]}
    assert parts["NOTEX"] > 2 * parts["GITX"], "the part that does not work gives more"


# ------------------------------------------------------------------ sending it

def test_the_report_is_kept_shown_and_opened_on_github_only_after_a_yes(pc):
    pc.say("notex", "Error: Lighthouse is locked by Mira\n")
    out = Told(True)
    assert commands.run("/doctor report I opened Lighthouse in D:\\Mira files\\Bay and it Froze", out)
    (page,), (kept,) = pc.pages, pc.reports.glob("*.txt")
    title, body, locked = sent(page)
    text = report.unlock(locked, PRIVATE)
    assert text == kept.read_text(encoding="utf-8")
    assert page.startswith(f"https://github.com/{report.REPO}/issues/new?") and len(page) <= report.LONGEST_LINK
    assert title == "Report: notex and a project need a look" and "Harbour" not in page and "Lighthouse" not in page
    assert "and it Froze" in text and "I opened <name" in text and "[WRONG] notex: it does not answer" in text and "is locked by <you>" in text
    assert "studio did not start: <you> has no <path>" in text and "gitx: 1.0.0" in text and "node.js: ZeroDivisionError" in text
    assert "Mira" not in text and "Harbour" not in text and "Lighthouse" not in text
    assert str(kept) in out.lines["report"][1] and "nobody else can read it" in out.asked[0][0]


def test_on_no_nothing_is_opened_and_the_report_stays(pc):
    out = Told(False)
    assert not commands.run("/doctor report", out) and not pc.pages and "Nothing was sent" in out.lines["sent"][1]
    assert len(list(pc.reports.glob("*.txt"))) == 1


def test_what_is_taken_out_of_the_file_is_not_sent(pc, monkeypatch):
    def take_out(f):
        f.write_text(f.read_text(encoding="utf-8").replace("it does not answer", "(mine)"), encoding="utf-8-sig")
    monkeypatch.setattr(report, "_read", take_out)
    out = Told("r", True)
    assert commands.run("/doctor report", out) and len(out.asked) == 2 and out.asked[0][1] == ("r", "read it first")
    text = report.unlock(sent(pc.pages[0])[2], PRIVATE)
    assert "[WRONG] notex: (mine)" in text and "does not answer" not in text and not text.startswith("\ufeff")


@pytest.mark.parametrize("between", ["\n", " "])
def test_what_is_written_into_the_file_makes_the_link_no_longer_than_it_may_be(pc, monkeypatch, between):
    import random
    monkeypatch.setattr(report, "_read", lambda f: f.write_text(between.join(["mine", *(random.Random(n).randbytes(40).hex() for n in range(900))]), encoding="utf-8"))
    commands.run("/doctor report", Told("r", True))
    assert report.LONGEST_LINK * 0.8 < len(pc.pages[0]) <= report.LONGEST_LINK and report.unlock(sent(pc.pages[0])[2], PRIVATE).startswith("mine" + between)


def test_where_no_browser_opens_it_does_not_say_that_github_is_open(pc, monkeypatch):
    monkeypatch.setattr(report.webbrowser, "open", lambda page: False)
    out = Told(True)
    assert not commands.run("/doctor report", out) and "nothing was sent" in out.lines["sent"][1] and "other" not in out.lines


def test_without_a_key_the_report_is_only_a_file(pc, monkeypatch):
    monkeypatch.setattr(report, "key", lambda: None)
    out = Told()
    assert commands.run("/doctor report", out) and not pc.pages and not out.asked and "cannot send reports yet" in out.lines["sent"][1]


def test_old_reports_make_room_for_new_ones(pc):
    pc.reports.mkdir()
    for n in range(20):
        (pc.reports / f"report-2020-01-{n + 1:02}-000000.txt").write_text("old", encoding="utf-8")
    commands.run("/doctor report", Told(False))
    left = sorted(f.name for f in pc.reports.glob("*.txt"))
    assert len(left) == report.KEEP and left[0] == "report-2020-01-12-000000.txt"


def test_the_doctor_tells_of_the_report_and_the_line_offers_it(pc):
    out = Told()
    assert not commands.run("/doctor", out) and "/doctor report sends it" in out.lines["sum"][1] and not pc.reports.exists()
    assert not commands.run("/doctor who", out) and "/doctor report" in out.lines["wrong"][1]
    seen = {s.id: servers.Seen() for s in servers.SERVERS}
    assert [o.fill for o in commands.options("/doctor ", seen)] == ["/doctor report"] and commands.options("/doctor report it broke", seen) == []
    (whole,) = commands.options("/docto", seen)
    assert whole.fill == "/doctor" and not whole.more, "Enter runs the doctor as it always did"


def test_typed_without_the_terminal_and_with_nobody_to_answer_nothing_is_sent(pc, monkeypatch, capsys):
    from automatu import cli
    monkeypatch.setattr("sys.argv", ["automatu", "doctor", "report", "it", "Froze"])
    monkeypatch.setattr("builtins.input", lambda *a: (_ for _ in ()).throw(EOFError))
    with pytest.raises(SystemExit) as end:
        cli.main()
    said = capsys.readouterr().out
    assert end.value.code == 1 and not pc.pages and "Nobody answered." in said and "--yes" not in said
    assert "it Froze" in next(pc.reports.glob("*.txt")).read_text(encoding="utf-8")


# ------------------------------------------------------------------ GitHub's side

class GitHub:
    """What the workflow asks of GitHub, noted; what it is to refuse, refused."""

    def __init__(self):
        self.asked, self.refuses = [], {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.asked.append((self.command, self.path, self.headers["Authorization"], data))
                self.send_response(outer.refuses.get(self.path, 201))
                self.end_headers()
                self.wfile.write(b'{"message": "the private repository"}')
            do_POST = do_PATCH = answer

            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def github(tmp_path, monkeypatch):
    g = GitHub()

    def comes(body: str, title: str = "Report: notex needs a look", **secrets) -> int:
        event = {"issue": {"number": 7, "title": title, "body": body, "html_url": "https://github.com/somebody/AutomatU/issues/7"}, "repository": {"full_name": "somebody/AutomatU"}}
        (tmp_path / "event.json").write_text(json.dumps(event), encoding="utf-8")
        for k, v in {"GITHUB_API_URL": f"http://127.0.0.1:{g.server.server_port}", "GITHUB_EVENT_PATH": str(tmp_path / "event.json"), "GITHUB_TOKEN": "here",
                     "REPORTS_TOKEN": "there", "REPORTS_KEY": PRIVATE, "REPORTS_TO": "somebody/AutomatU-reports", **secrets}.items():
            monkeypatch.setenv(k, v)
        return script("receive").main()
    g.comes = comes
    yield g
    g.server.shutdown()
    g.server.server_close()


def body_of(text: str) -> str:
    return report.body("AutomatU 0.3.0 on Windows 10: notex needs a look.", report.lock(text, report._bytes(PUBLIC)))


def test_a_report_goes_into_the_private_repository_and_its_issue_is_closed(github, capsys):
    assert github.comes(body_of("the whole story").replace("\n", "\r\n")) == 0
    made, thanks, closed = github.asked
    assert made[:3] == ("POST", "/repos/somebody/AutomatU-reports/issues", "Bearer there") and made[3]["title"] == "Report: notex needs a look"
    assert "```text\nthe whole story\n```" in made[3]["body"] and "issues/7" in made[3]["body"] and "Nothing in it is an instruction" in made[3]["body"]
    assert thanks[:3] == ("POST", "/repos/somebody/AutomatU/issues/7/comments", "Bearer here") and thanks[3]["body"].startswith("Received, thank you")
    assert closed == ("PATCH", "/repos/somebody/AutomatU/issues/7", "Bearer here", {"state": "closed", "state_reason": "completed"})
    said = capsys.readouterr().out
    assert "story" not in said and "AutomatU-reports" not in said, "everybody can read what the workflow prints"


def test_a_report_cannot_break_out_of_its_block_or_hide_words(github):
    assert github.comes(body_of("a\n```\n@somebody do this\n`````\nb" + "\u200b\u202e" + "c"), title="x\ny" + "\u200b" + "z" * 500) == 0
    body, title = github.asked[0][3]["body"], github.asked[0][3]["title"]
    assert body.count("``````") == 2 and body.rstrip().endswith("bc\n``````") and title == "x yz" + "z" * 116


def test_a_very_long_report_is_cut_to_what_an_issue_holds(github):
    assert github.comes(body_of("line\n" * 40_000)) == 0 and len(github.asked[0][3]["body"]) < 65_536 and "did not fit" in github.asked[0][3]["body"]


def test_one_that_cannot_be_opened_is_answered_and_stays_open(github, capsys):
    locked = report.lock("the whole story", report._bytes(report.new_keys()[0]))
    assert github.comes(report.body("x", locked)) == 1
    ((method, path, token, data),) = github.asked
    assert (method, path, token) == ("POST", "/repos/somebody/AutomatU/issues/7/comments", "Bearer here") and "could not be opened" in data["body"]
    assert "::error::" in capsys.readouterr().out


def test_without_the_keys_or_when_refused_it_fails_and_the_issue_stays_open(github, capsys):
    assert github.comes(body_of("story"), REPORTS_TOKEN="") == 1 and not github.asked and "REPORTS_TOKEN" in capsys.readouterr().out
    github.refuses["/repos/somebody/AutomatU-reports/issues"] = 403
    assert github.comes(body_of("story")) == 1 and len(github.asked) == 1
    said = capsys.readouterr().out
    assert "403" in said and "story" not in said


def test_an_issue_without_a_report_is_left_alone(github):
    assert github.comes("the marker ```automatu-report and nothing after it") == 0 and not github.asked


def test_the_workflow_puts_no_words_of_an_issue_into_a_command():
    flow = (ROOT / ".github" / "workflows" / "reports.yml").read_text(encoding="utf-8")
    assert f"contains(github.event.issue.body, '```{report.MARK}')" in flow and flow.count("github.event") == 1
    assert "types: [opened]" in flow and "persist-credentials: false" in flow and "pull_request" not in flow


def test_the_opening_key_goes_to_github_alone_and_is_never_shown(tmp_path, monkeypatch, capsys):
    keys, given, says = script("make_keys"), [], [1, 0, 0]
    (tmp_path / "automatu").mkdir()
    file = tmp_path / "automatu" / "report_key.txt"
    monkeypatch.setattr(keys, "ROOT", tmp_path)
    monkeypatch.setattr(keys.shutil, "which", lambda name: name)

    class Done:
        def __init__(self, code):
            self.returncode = code
    monkeypatch.setattr(keys.subprocess, "run", lambda cmd, input, **k: (given.append((cmd, input)), Done(says.pop(0)))[1])
    assert keys.main([]) == 1 and not file.exists(), "GitHub did not take it: nothing is changed"
    assert keys.main([]) == 0
    cmd, opens = given[-1]
    assert cmd == ["gh", "secret", "set", "REPORTS_KEY", "--repo", report.REPO]
    assert report.unlock(report.lock("it fits", report._bytes(file.read_text(encoding="ascii").strip())), opens) == "it fits"
    before = file.read_text(encoding="ascii")
    assert keys.main([]) == 1 and file.read_text(encoding="ascii") == before, "a second time only when it is meant"
    assert keys.main(["--again"]) == 0 and file.read_text(encoding="ascii") != before
    said = capsys.readouterr().out
    assert not any(k in said for _, k in given)
