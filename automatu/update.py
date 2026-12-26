"""/update: the newest release of AutomatU, and with it the GitX and the CanvasX
Studio that release was tried with (t-72666426d9). And /update back.

The version in use does the work. It installs the new one beside itself
(versions.py), saves the data and tries the new one on the copy the backup was
read back into (backup.py). Only then do the servers stop, the new version opens
the real data and starts what ran, and the doctor has to find working whatever
worked before. The command changes over last. Whatever goes wrong before that
leaves this version in use, with its data, programs and servers as they were;
also after the PC went off half way, when AutomatU is next opened.

A new version is asked by running it: python -m automatu.update look, prepare or
finish. These three, what they read and what they answer are what every version
has to go on understanding, as the one that asks is always another one.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import psutil

from . import backup, commands, localdb, servers, settings, setup, versions

APPS = {"gitx": "GitX", "studio": "CanvasX Studio"}
GOES_ALONG = {"gitx": (".gitx",), "studio": (".gitx", "studio.config.json", "tools")}     # what is the user's in their folders
WITH = {"gitx": ("gitx",), "studio": ("studio", "notex", "ragx", "canvasx")}     # the servers that run from them
NEWS = 8                 # lines of what is new
ROOM = 1500              # megabytes a version needs while it is brought, beside the copies of the data


# ------------------------------------------------------------------ what every version answers

def contents() -> dict[str, int]:
    """What AutomatU finds in its data, by opening it as its pages do. A new
    version has to find the same on a copy: these names do not change."""
    from . import binding, canvases, maps, planner
    from .store import db
    count = lambda table: db().execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    return {"projects": len(binding.all_bindings()), "canvases": len(canvases.added()), "maps": count("map_run"),
            "places on the newest maps": sum(len(maps._map(m["repo"], m["id"])["places"]) for m in maps.mapped_repos()),
            "cards": len(planner.cards()), "designs": len([planner.design(d["id"]) for d in planner.designs()]),
            "chat messages": count("desk_message")}


def look(told: dict, out: commands.Out) -> dict:
    """The copy of the data that is named, brought up to date for this version and opened. With none named there is no data yet."""
    from .store import close, migrate
    said = {"version": versions.mine(), "changed": [], "contents": {}, "apps": {"gitx": setup.GITX[1], "studio": setup.STUDIO[1]}}
    if told.get("database"):
        os.environ[settings.ENV["database"]] = told["database"]
        try:
            said |= {"changed": migrate(backed_up=True), "contents": contents()}
        finally:
            close()
    return said


def prepare(told: dict, out: commands.Out) -> dict:
    """The programs this version was tried with, fetched beside the ones there are."""
    get = {"gitx": setup.get_gitx, "studio": setup.get_studio}
    for id in told["apps"]:
        repo = {"gitx": setup.GITX, "studio": setup.STUDIO}[id]
        at = setup.aside(id, repo[1])
        if at.exists():                      # from a try that was interrupted: it may be whole or not
            setup.patiently(lambda: setup.remove(at))
        out.line(id, "busy", APPS[id], "fetching")
        get[id](lambda text, bar=None: out.line(id, "busy", APPS[id], text, bar), at)
        out.line(id, "on", APPS[id], "is ready beside the one you have")
    return {}


def finish(told: dict, out: commands.Out) -> dict:
    """The real data opened by this version, what ran started again, and what worked asked whether it works."""
    from .store import close, migrate
    ids, lines, changed = told["start"], _Kept(out), []
    started = commands._start_these([i for i in ids if i == "database"], lines)
    if started and told["data"]:
        out.line("data", "busy", "your data", "opening it")
        try:
            changed = migrate(backed_up=True)
        finally:
            close()
        out.line("data", "on", "your data", "is all there")
    if not started or not commands._start_these([i for i in ids if i != "database"], lines):
        raise RuntimeError("; ".join(f"{i} did not start: {said}" for i, said in lines.off.items()))
    out.line("works", "busy", "doctor", "looking at each part")
    for tries in range(3):                   # one that has just started may still be putting its things in place
        bad = _not_working(told["worked"])
        if not bad or tries == 2:
            break
        threading.Event().wait(4)
    if bad:
        raise RuntimeError("; ".join(f"{n} worked before and does not now: {said}" for n, said in bad.items()))
    out.line("works", "on", "doctor", "everything that worked still works")
    return {"changed": changed}


class _Kept:
    """An Out that also keeps what did not go."""

    def __init__(self, out: commands.Out):
        self.out, self.off = out, {}

    def line(self, key, mark="", name="", text="", bar=None):
        if mark == "off":
            self.off[key] = text
        self.out.line(key, mark, name, text, bar)

    def moving(self, id, how):
        self.out.moving(id, how)


def _working() -> list[str]:
    from .doctor import checks
    from .store import close
    try:
        said = [(name, works) for name, works, _ in checks()]
        return [name for name in dict.fromkeys(n for n, works in said if works) if (name, False) not in said]       # one can be a server that runs and a program that lacks something
    finally:
        close()


def _not_working(names: list[str]) -> dict[str, str]:
    from .doctor import checks
    from .repotools import offered
    from .store import close
    try:
        bad = {name: said for name, works, said in checks() if name in names and not works}
    finally:
        close()
    if "automatu mcp" in names:              # the command agents run still starts the version before: this one is asked itself
        try:
            offered(sys.executable, ["-P", "-m", "automatu.cli", "mcp"], {}, str(Path.home()))
        except Exception as e:
            bad["automatu mcp"] = " ".join(str(e).split())
    return bad


class _Told:
    """The Out of a version that is asked: each thing is a line the one that asks reads."""

    def line(self, key, mark="", name="", text="", bar=None):
        _say(line=[key, mark, name, text, bar])

    def moving(self, id, how):
        _say(moving=[id, how])


def _say(**what) -> None:
    print(json.dumps(what), flush=True)


def _answer(argv: list[str]) -> int:
    asked = {"look": look, "prepare": prepare, "finish": finish}.get(argv[0] if argv else "")
    if asked is None:
        print("This is asked by /update, not typed.", file=sys.stderr)
        return 2
    try:
        told = json.loads(sys.stdin.read() or "{}")
        if told.get("asks"):
            _ends_with(told["asks"])
        servers.programs_in_path()
        _say(done=asked(told, _Told()))
        return 0
    except Exception as e:                   # whatever it is, the version that asks goes back and says it
        _say(failed=" ".join(str(e).split()) or type(e).__name__)
        return 1


def _ends_with(pid: int) -> None:
    """This program ends when the one that asks does, such as by its window being
    closed: what puts everything back must not have another one working against it."""
    def wait():
        try:
            psutil.Process(pid).wait()
        except psutil.Error:
            pass
        os._exit(1)
    threading.Thread(target=wait, daemon=True).start()


def _ask(at: Path, what: str, told: dict, out: commands.Out) -> dict:
    """Another version asked, its lines handed on as they come."""
    p = subprocess.Popen([str(versions.python(at)), "-P", "-X", "utf8", "-m", "automatu.update", what], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    said: list[str] = []
    beside = threading.Thread(target=lambda: said.extend(p.stderr), daemon=True)
    beside.start()
    try:
        with p.stdin:
            p.stdin.write(json.dumps({**told, "asks": os.getpid()}))
    except OSError:                          # it ended before it was asked: what it said tells why
        pass
    done, failed = None, ""
    for ln in p.stdout:
        try:
            got = json.loads(ln)
        except ValueError:                   # something printed that is not for here
            continue
        if not isinstance(got, dict):
            continue
        if "line" in got:
            out.line(*got["line"])
        elif "moving" in got:
            out.moving(*got["moving"])
        done, failed = got.get("done", done), got.get("failed", failed)
    p.wait()
    beside.join(5)
    if p.returncode or done is None:
        raise RuntimeError(failed or " ".join(" ".join(said).split())[-300:] or f"it ended with {p.returncode}")
    return done


# ------------------------------------------------------------------ what is under way

def _file() -> Path:
    return settings.home() / "update.json"


def _note(state: dict) -> None:
    settings.put(_file(), json.dumps({**state, "pid": os.getpid(), "made": psutil.Process().create_time()}, indent=1))


def _noted() -> tuple[dict, bool]:
    """What an update wrote down, and whether the program that wrote it still runs."""
    try:
        state = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, False
    try:
        return state, abs(psutil.Process(state["pid"]).create_time() - state["made"]) < 1
    except (psutil.Error, KeyError, TypeError):
        return state, False


def interrupted() -> bool:
    """Whether an update had begun to change things and its program is gone."""
    state, runs = _noted()
    return "stopped" in state and not runs


def recover(out: commands.Out) -> None:
    """After a stop half way everything is put back as it was: the version in
    use is still the one before, as changing over to the new one is the last step."""
    state, _ = _noted()
    if versions._same(versions.in_use(), state["folder"]):        # all that was missing was to say so
        _file().unlink()
        return
    _note(state)                             # so that another window leaves it to this one
    out.line("back", "busy", text=f"The change to AutomatU {state['to']} was interrupted. Putting everything back as it was.")
    _undo(state, out)
    out.line("back", "on", text=f"AutomatU {versions.mine()} is as it was before. /update tries again.")


def _undo(state: dict, out: commands.Out) -> None:
    """Everything a change that did not work had changed. Each part is tried
    whatever became of the one before, and what could not be undone is said."""
    lacks, lines = [], _Kept(out)

    def tried(what: str, do: Callable[[], object]) -> bool:
        try:
            do()
            return True
        except Exception as e:
            lacks.append(f"{what}: {' '.join(str(e).split())}")
            return False
    tried("the servers", lambda: (servers.end_starting(state["stopped"]), commands._stop_these(commands._going(state["stopped"], servers.look()), out)))
    for id, (old, new) in state["apps"].items():
        tried(APPS[id], lambda: _swap(id, new, old, carry=False))
    if state["settings"] is not None:
        tried("the settings", lambda: settings.put(settings.file(), state["settings"]))
    if state["opened"]:
        out.line("data", "busy", "your data", "putting it back as it was")
        whole = tried("your data", lambda: ("database" in state["stopped"] and servers.start("database"), backup.put_back(Path(state["kept"]))))
        out.line("data", "on" if whole else "off", "your data", "is as it was" if whole else "could not be put back")
    tried("the servers", lambda: commands._start_these([i for i in commands.IDS if i in state["stopped"] and not servers.look()[i].running], lines))
    lacks += [f"{i}: {said}" for i, said in lines.off.items()]
    if lacks:
        raise RuntimeError(f"Not everything could be put back. {'; '.join(lacks)}." + (f" Your data as it was is in {state['kept']}" if state["kept"] else ""))
    _file().unlink(missing_ok=True)
    if state["brought"]:
        _drop(Path(state["folder"]), state["apps"])


def _drop(at: Path | None, apps: dict[str, list[str]]) -> None:
    """What was brought and is not used after all. One still held goes at the next update."""
    for do in (*([lambda: versions.remove(at)] if at else []), *(lambda p=setup.aside(id, new): setup.remove(p) for id, (_, new) in apps.items())):
        try:
            do()
        except (RuntimeError, OSError):
            pass


# ------------------------------------------------------------------ GitX and CanvasX Studio

def _fetched_here(id: str) -> bool:
    """Whether it is in the folder AutomatU keeps it in, and not in one of the user's own."""
    at = Path(settings.get(id))
    return versions._same(at.parent, settings.apps())


def _moving(want: dict[str, str], out: commands.Out) -> dict[str, list[str]]:
    """Which of the two change with the version, from which commit to which.
    One in a folder of the user's own, or changed by the user, stays."""
    todo = {}
    for id in APPS:
        at, new = Path(settings.get(id)), want[id]
        if not at.is_dir():                  # not here yet: /setup brings it
            continue
        old = setup.commit_of(at)
        if old == new:
            continue
        if not _fetched_here(id) or not old:
            out.line(id, "on", APPS[id], f"stays as it is, in a folder of your own: {at}")
        elif setup.changed_in(at):
            out.line(id, "on", APPS[id], f"stays as it is, as files in it were changed: {at}")
        else:
            todo[id] = [old, new]
    return todo


def _swap(id: str, old: str, new: str, carry: bool = True) -> None:
    """The program at one commit moved aside and the other put in its place;
    with carry, the settings it has go along. Stopped between the two moves,
    the next try goes on from there."""
    at = Path(settings.get(id))
    if setup.commit_of(at) == new:
        return
    comes, goes = setup.aside(id, new), setup.aside(id, old)
    if not comes.is_dir():
        raise RuntimeError(f"it is no longer in {comes}")
    for name in GOES_ALONG[id] if carry else ():
        there = at / name
        if there.is_dir():                   # GitX's notes on commits came with the program itself
            shutil.copytree(there, comes / name, dirs_exist_ok=True, ignore=lambda d, names: ["commits"] if Path(d) == at / ".gitx" else [])
        elif there.is_file():
            shutil.copy2(there, comes / name)
    if at.exists():
        try:
            setup.patiently(lambda: setup.remove(goes))
            setup.patiently(lambda: os.replace(at, goes))
        except PermissionError:
            raise RuntimeError(f"{APPS[id]}'s folder is in use by another program, such as an agent's conversation: close it and try again") from None
    try:
        setup.patiently(lambda: os.replace(comes, at))
    except OSError:
        if goes.is_dir():
            os.replace(goes, at)
        raise


def _tidy() -> None:
    """What earlier versions left goes, but for the one there is to go back to."""
    versions.tidy()
    keep = {setup.aside(id, old).name for id, (old, _) in (versions.before().get("apps") or {}).items()}
    for id in APPS:
        at = Path(settings.get(id))
        for d in at.parent.glob(f"{at.name}.*") if _fetched_here(id) else ():
            if re.fullmatch(r"[0-9a-f]{8}", d.name.rsplit(".", 1)[1]) and d.name not in keep:
                try:
                    setup.remove(d)
                except OSError:              # still in use: next time
                    pass


# ------------------------------------------------------------------ the change itself, there and back

def _change(to: str, at: Path, apps: dict[str, list[str]], kept: Path | None, before: dict | None, worked: list[str], out: commands.Out,
            data: Path | None = None) -> bool:
    """From here on things change: what runs stops, and either the other version
    has everything and works, or all of it is as it was before. kept is the
    data as it is now, None when there is none; data, what is to take its place."""
    was, f, seen = versions.mine(), settings.file(), servers.look()
    touched = {"automatu", *(i for id in apps for i in WITH[id]), *(["database"] if localdb.serves(settings.get("database")) else [])}
    state = {"to": to, "folder": str(at), "brought": before is not None, "apps": apps, "kept": str(kept or ""), "opened": False,
             "settings": f.read_text(encoding="utf-8-sig") if f.is_file() else None, "stopped": [i for i in commands.IDS if i in touched and seen[i].running]}
    _note(state)
    try:
        if not commands._stop_these(commands._going([i for i in state["stopped"] if i != "database"], seen), out):
            raise RuntimeError("not every server would stop")
        if kept and not backup.still(kept):  # something was written since, such as a new map: that is kept too
            state["kept"] = str(backup.make(lambda text, bar=None: out.line("kept", "busy", "backup", text, bar)))
            kept.unlink()
            out.line("kept", "on", "backup", f"with what came in since: {state['kept']}")
            _note(state)
        if not commands._stop_these([i for i in state["stopped"] if i == "database"], out):
            raise RuntimeError("the database would not stop")
        for id, (old, new) in apps.items():
            out.line(id, "busy", APPS[id], "changing over")
            _swap(id, old, new)
            out.line(id, "on", APPS[id], "changed over, with its settings")
        state["opened"] = kept is not None
        _note(state)
        if data:
            if "database" in state["stopped"]:
                servers.start("database")
            backup.put_back(data, lambda text, bar=None: out.line("data", "busy", "your data", text, bar))
        _ask(at, "finish", {"start": state["stopped"], "worked": worked, "data": kept is not None}, out)
        versions.choose(to, at, {**before, "backup": Path(state["kept"]).name if kept else ""} if before else None)
    except Exception as e:                   # whatever it is, everything goes back
        out.line("why", "off", text=f"AutomatU {to} did not work here: {' '.join(str(e).split())}")
        try:
            _undo(state, out)
            out.line("end", "off", text=f"AutomatU {was} is back, with your data as it was.")
        except RuntimeError as left:
            out.line("end", "off", text=f"AutomatU {was} is still the one in use. {left}")
        return False
    _file().unlink(missing_ok=True)
    _tidy()
    return True


def _asks(first: str, touched: list[str]) -> str:
    seen, said = servers.look(), [first]
    if foreign := [i for i in touched if seen[i].running and not seen[i].ours]:
        one = len(foreign) == 1
        said.append(f"{commands.names(foreign)} {'was' if one else 'were'} started by something else: if {'it has' if one else 'they have'} to stop, {'it is' if one else 'they are'} started again from here.")
    if n := servers.others_at_the_database():
        said.append(f"{n} other {'program uses' if n == 1 else 'programs use'} the database, such as an agent's conversation, and {'loses' if n == 1 else 'lose'} it for a moment.")
    return " ".join(said)


def _data() -> bool:
    """Whether there is any data yet, with the database that holds it running from here on."""
    if servers.look()["database"].running:
        return True
    if localdb.serves(settings.get("database")):
        servers.start("database")
        return True
    if setup._database()[0]:                 # one of the user's own, which is not started from here
        raise RuntimeError("the database your settings name does not answer, and your data has to be saved first")
    return False


def _refused(out: commands.Out) -> bool | None:
    """Whether there is nothing for /update to do here, said; None when there is."""
    if at := versions.source():
        out.line("end", "on", text=f"AutomatU runs from its source here, in {at}, so Git brings a new version. Nothing was changed.")
        return True
    if not versions.by_the_line():
        out.line("end", "off", text=f"AutomatU was not installed with its install line here, so it is updated the way it was installed. The line is: {versions.LINE}")
        return False
    if not versions.this_one():
        out.line("end", "off", text="Another version took this one's place since it was opened. Close this window's AutomatU with /quit, and type automatu again.")
        return False
    if interrupted():
        recover(out)
    elif _noted()[1]:
        out.line("end", "off", text="Another window is changing the version now. Try again when it is done.")
        return False
    return None


def news(notes: str) -> list[str]:
    """What a release says is new, as plain lines: what stands under its heading with that word, or its first words."""
    lines = notes.replace("\r", "").split("\n")
    at = next((n + 1 for n, ln in enumerate(lines) if re.match(r"#+ .*\bnew\b", ln, re.I)), 0)
    out = []
    for ln in lines[at:]:
        if ln.startswith("#"):
            break
        ln = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", ln).replace("**", "").replace("`", "").strip()
        if ln:
            out.append(re.sub(r"^[-*] ", "- ", ln))
    return out[:NEWS]


def update(words: list[str], out: commands.Out) -> bool:
    if words not in ([], ["newest"], ["back"]):
        out.line("wrong", "off", text="/update brings the newest version, and /update back returns to the one before it.")
        return False
    if (said := _refused(out)) is not None:
        return said
    try:
        return _back(out) if words == ["back"] else _bring(out)
    finally:
        if "stopped" not in _noted()[0]:     # nothing had begun to change: there is nothing to put back
            _file().unlink(missing_ok=True)


def _bring(out: commands.Out) -> bool:
    was = versions.mine()
    out.line("look", "busy", text="Asking GitHub which version is the newest.")
    new = versions.newest()
    if versions.number(new.version) <= versions.number(was):
        out.line("look", "on", text=f"You have the newest version, {was}.")
        return True
    out.line("look", "on", text=f"AutomatU {new.version} is out. You have {was}.")
    for n, ln in enumerate(news(new.notes)):
        out.line(f"news {n}", text=ln)
    data = _data()
    need = ROOM + (3 * _megabytes() if data else 0)
    if setup.room(settings.home()) < need:
        out.line("end", "off", text=f"There is not enough room: {commands._size(need)} is needed for a while and {commands._size(setup.room(settings.home()))} is free where {settings.home()} is.")
        return False
    if not out.ask(_asks(f"Bring AutomatU {new.version}?" + (" Your data is saved first, and the new version is tried on a copy of it." if data else "") + " The servers stop only for the last part.",
                         ["automatu", *(i for id in APPS if _fetched_here(id) for i in WITH[id])])):
        out.line("end", "off", text="Nothing was changed.")
        return False

    # Nothing in use is touched until all of this went well.
    at, kept, apps, tried = None, None, {}, "_update_tried"
    _note({"to": new.version})
    try:
        at = versions.install(new.version, new.zip, lambda text, bar=None: out.line("new", "busy", new.version, text, bar))
        out.line("new", "on", new.version, "is installed beside this one")
        copy = has = None
        if data:
            kept = backup.make(lambda text, bar=None: out.line("kept", "busy", "backup", text, bar), copy=tried)
            out.line("kept", "on", "backup", f"{max(1, kept.stat().st_size // 1_000_000)} MB, read back and compared: {kept}")
            copy = backup.beside(settings.get("database"), backup._named(settings.get("database")) + tried)
            out.line("tried", "busy", "trial", f"{new.version} opens the copy of your data")
            has = _ask(Path(sys.prefix), "look", {"database": copy}, out)["contents"]
        finds = _ask(at, "look", {"database": copy}, out)
        if finds["version"] != new.version:
            raise RuntimeError(f"the release named {new.version} says it is {finds['version']}")
        if has:
            if lost := [k for k, n in has.items() if finds["contents"].get(k) != n]:
                raise RuntimeError(f"on a copy of your data {new.version} does not find the same {commands.names(lost)}")
            there = [f"{n} {k}" for k, n in has.items() if n and k in ("projects", "maps", "designs", "chat messages")]
            out.line("tried", "on", "trial", f"{new.version} finds all of your data" + (f": {commands.names(there)}" if there else ""))
        apps = _moving(finds["apps"], out)
        if apps:
            _ask(at, "prepare", {"apps": list(apps)}, out)
        out.line("works", "busy", "doctor", "looking at what works now")
        worked = _working()
        out.line("works", "on", "doctor", f"{len(worked)} parts work now")
    except commands.FAILS as e:
        _drop(at, apps)
        out.line("end", "off", text=f"Nothing was changed, and {was} goes on as before: {' '.join(str(e).split())}")
        return False
    finally:
        if data:
            try:
                backup.drop(settings.get("database"), tried)
            except commands.FAILS:           # the next update makes it anew
                pass

    if not _change(new.version, at, apps, kept, {"version": was, "folder": sys.prefix, "changed": bool(finds["changed"]), "apps": apps}, worked, out):
        return False
    out.line("end", "on", text=f"AutomatU {new.version} is in use. /update back returns to {was}. An agent gets it from its next conversation.")
    out.reopen()
    return True


def _megabytes() -> int:
    """How much the data is, asked on a connection that is closed again."""
    from .store import close, db
    try:
        return db().execute("SELECT pg_database_size(current_database())").fetchone()[0] // 1_000_000
    finally:
        close()


def _back(out: commands.Out) -> bool:
    """The version before, with its programs, and with data it can read."""
    was, now = versions.before(), versions.mine()
    if not was:
        out.line("end", "off", text="There is no earlier version to go back to.")
        return False
    then = backup.folder() / was["backup"] if was["changed"] else None
    if then and not then.is_file():
        out.line("end", "off", text=f"{was['version']} needs your data as it was then, and that backup is gone: {then}")
        return False
    data = _data()
    # One the user has since moved to a folder of their own stays there.
    apps = {id: [new, old] for id, (old, new) in was["apps"].items() if setup.commit_of(Path(settings.get(id))) == new and setup.aside(id, old).is_dir()}
    when = then.name[:16].replace(".", ":") if then else ""
    if not out.ask(_asks(f"Go back to AutomatU {was['version']}? " + (f"{now} keeps your data in a way {was['version']} cannot read, so it goes back to how it was on {when}. "
                                                                     "What you did since is kept in a backup." if then else "Your data stays as it is."),
                         ["automatu", *(i for id in apps for i in WITH[id])])):
        out.line("end", "off", text="Nothing was changed.")
        return False
    _note({"to": was["version"]})
    try:
        out.line("works", "busy", "doctor", "looking at what works now")
        worked = _working()
        out.line("works", "on", "doctor", f"{len(worked)} parts work now")
        kept = backup.make(lambda text, bar=None: out.line("kept", "busy", "backup", text, bar)) if data else None
        if kept:
            out.line("kept", "on", "backup", f"what you have now: {kept}")
    except commands.FAILS as e:
        out.line("end", "off", text=f"Nothing was changed: {' '.join(str(e).split())}")
        return False
    if not _change(was["version"], Path(was["folder"]), apps, kept, None, worked, out, then):
        return False
    out.line("end", "on", text=f"AutomatU {was['version']} is back." + (f" What you did since {when} is kept in {backup.folder()}." if then else ""))
    out.reopen()
    return True


if __name__ == "__main__":
    sys.exit(_answer(sys.argv[1:]))
