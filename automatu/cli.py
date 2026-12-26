"""automatu - the command line.

  automatu                        the terminal: the servers, started and stopped by /commands,
                                  the keyboard or the mouse
  automatu start|stop|restart [SERVER ...]
                                  one server, or all of them; --yes answers its questions
  automatu status                 every server and its port
  automatu open SERVER            its page in the browser
  automatu logs SERVER            what it last said
  automatu setup                  look for everything AutomatU needs, and install what is missing
  automatu model [NAME]           the search models, or choose one for RAGX
  automatu init [FOLDER | sample]  put the workflow into a project, or make a small finished one to look at
  automatu doctor                 check that every part works
  automatu update [back]          bring the newest version, or return to the one before
  automatu connect [claude|antigravity]
                                  what each is connected to, or connect one to AutomatU, GitX and NoteX
  automatu bind <repo> <canvas> [--totem NAME] [--plan NAME] [--replace]
                                  bind a repository to the canvas that plans it,
                                  naming the totem that is the plan, and the plan
                                  whose labelled totems join it
  automatu sources <repo>         what AutomatU reads for it: regions, commits,
                                  thoughts, and the sections of its canvas
  automatu align <repo>           place its regions under the plan's sections
                                  and keep the map as a snapshot
  automatu calibrate [--vote] [--write]  set the placement numbers (or the neighbours' vote) on the Harness canvas
  automatu serve [--port 7790]    the map view on 127.0.0.1, making a new map on
                                  every commit or plan change (--no-watch to only show)
  automatu agent register|leave <repo> --agent NAME
                                  an agent answers for a repository, or steps down
  automatu agents                 who answers for which repository
  automatu notices [<repo>] [--refresh]
                                  the boxes the code has moved past, and work in progress
  automatu notices close ID --by NAME (--done | --still-right | --ignored) "what, or why"
                                  close a notice, saying what was done
  automatu cards add FILE         add cards to the Build Planner from a JSON list, or
                                  bring the ones already there up to date
  automatu cards list             the Build Planner's cards, as that JSON
  automatu db create              make AutomatU's own database on this PC, no Docker needed
  automatu db start|stop|status   start it, stop it, or say where it is (it also
                                  starts by itself when something needs it)
  automatu db backup              save the data to a file, read it back and compare
  automatu db restore FILE        put the data back as it is in one; what is there now
                                  is saved first
  automatu mcp                    the MCP server over stdio, for agents on any platform (read-only)
  automatu export-showcase --canvas NAME [--canvas NAME ...] --out FILE [--newest-only]
                                  the page for those canvases, scrubbed, as one file
                                  for a cloud AutomatU to serve (run on this PC)
  automatu ingest-showcase FILE   check that file again and make it the showcase this
                                  AutomatU serves in cloud mode
  automatu pass create --label "who it is for" [--runs 3]
                                  make a one-time demo pass for the cloud showcase
  automatu pass list              the demo passes and how many runs each has used
  automatu pass revoke <code-or-hint>
                                  revoke a demo pass
"""
from __future__ import annotations

import argparse
import sys

from . import servers, settings, versions
from .store import close, migrate

try:
    settings.read()
except settings.Unreadable as e:   # said in words, before anything is started on the defaults
    sys.exit(f"automatu: {e}")


def _terminal(a) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError("the terminal needs a window to draw in; automatu -h lists what can be typed instead")
    try:
        from .terminal import Terminal
    except ModuleNotFoundError as e:
        raise RuntimeError(f"the terminal needs {e.name}: pip install \"automatu[terminal]\"") from None
    terminal = Terminal()
    terminal.run()
    return versions.AGAIN if terminal.again else 0


def _inside(a) -> None:
    from . import commands
    if a.what == "agentchat":         # in the window it is typed in
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise RuntimeError("the chats need a window to be drawn in: type automatu agentchat in a terminal")
        try:
            from .chatwindow import ChatWindow
        except ModuleNotFoundError as e:
            raise RuntimeError(f"the chat window needs {e.name}: pip install \"automatu[terminal]\"") from None
        ChatWindow(a.group).run()
        return
    a.command, a.about = "automatu", ["-" + a.what]
    _command(a)


def _command(a) -> None:
    """One of the terminal's own commands, typed without it."""
    from . import commands
    if not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")      # into a file or a pipe, Windows' own letters have no ■
    if not commands.run(" ".join([a.command, *getattr(a, "about", [])]), commands.Lines(getattr(a, "yes", None), getattr(a, "folder", ""))):
        sys.exit(1)


def _bind(a) -> None:
    from .binding import bind
    r = bind(a.repo, a.canvas, totem=a.totem, replace=a.replace, plan=a.plan)
    where = r["canvas"] + (" > " + r["totem"] if r["totem"] else "") + (f" (plan {r['plan']})" if r.get("plan") else "")
    if r["changed"]:
        print(f"bound {r['repo']} to {where}" + (f" (was {r['was']})" if r.get("was") else ""))
    else:
        print(f"{r['repo']} is already bound to {where}")


def _sources(a) -> None:
    from .binding import binding_of, plan_name, plan_sections, plan_totems, repo_key
    from .sources.canvas import read_canvas
    from .sources.gitx import read_repo
    repo = read_repo(repo_key(a.repo))
    with_thoughts = sum(1 for r in repo.regions if r.thoughts)
    print(f"{repo.dir} at {repo.head}: {len(repo.regions)} regions ({with_thoughts} with linked thoughts), "
          f"{len(repo.commits)} commits, {len(repo.thoughts)} thoughts")
    b = binding_of(a.repo)
    if not b:
        print("not bound to a canvas yet: automatu bind <repo> <canvas>")
        return
    canvas = read_canvas(b["canvas"])
    from .sources.canvas import read_canvas_script
    script = read_canvas_script(b["canvas"])
    plan = plan_sections(b, canvas.sections, script)
    totems = plan_totems(b, script)
    name = plan_name(b, script)
    print(f"canvas {b['canvas']}: {len(canvas.sections)} sections, {len(plan)} in the plan"
          + (f" ({b['totem']})" if b["totem"] and not name else ""))
    if name:
        print(f"plan {name}: " + ", ".join(sorted(totems or [])))
    for s in plan:
        print("  " + s.address)


def _align(a) -> None:
    from .maps import make_map
    m = make_map(a.repo)
    print(f"map {m['run']}: {m['repo']} at {m['head']} on {m['canvas']} - {m['placed']} of {m['regions']} regions placed, "
          f"{m['regions'] - m['placed']} not yet placed")
    count: dict[str, int] = {}
    for p in m["places"]:
        for s in p.sections:
            count[s] = count.get(s, 0) + 1
    for s in m["sections"]:
        print(f"  {count.get(s, 0):4d}  {s}")
    shared = sum(1 for p in m["places"] if len(p.sections) > 1)
    if shared:
        print(f"  {shared} of the placed regions sit in more than one section")
    from .notices import refresh
    n = refresh(m["repo"])
    print(f"notices: {n['added']} commits added, {n['closed']} closed by a tick - automatu notices to read them")


def _calibrate(a) -> None:
    from .calibrate import calibrate_vote, run
    if a.vote:
        calibrate_vote(write=a.write)
    else:
        run(write=a.write)


def _serve(a) -> None:
    from .serve import serve
    print(f"map view on http://127.0.0.1:{a.port}" + ("" if a.no_watch else ", making a new map on every commit or plan change") + "  (Ctrl+C to stop)")
    serve(port=a.port, watch=not a.no_watch)


def _agent(a) -> None:
    from .notices import leave, register
    if a.action == "register":
        r = register(a.agent, a.repo, a.note or "")
        print(f"{r['agent']} answers for {r['repo']} since {r['since']}" if r["changed"] else f"{r['agent']} already answers for {r['repo']}, since {r['since']}")
    else:
        r = leave(a.agent, a.repo, a.note or "")
        print(f"{r['agent']} no longer answers for {r['repo']}")


def _agents(a) -> None:
    from .notices import agents
    got = agents()
    if not got:
        print("no agent answers for a repository yet: automatu agent register <repo> --agent NAME")
    for g in got:
        print(g["agent"])
        for r in g["repos"]:
            print(f"  {r['name']}  since {r['since']}  {r['behind']} boxes behind, {r['progress']} in progress")


def _commit_line(c: dict) -> str:
    regs = "; ".join(f"{x['file']} {x['name']} {x['start']}-{x['end']}" for x in c["regions"])
    return f"      {c['sha'][:7]} {c['at'][:16].replace('T', ' ')} UTC  {c['state']}  {c['subject']}\n        {regs}"


def _notices(a) -> None:
    from .binding import repo_key
    from .notices import close_notice, notices, refresh
    if a.target and a.target[0] == "close":
        if len(a.target) < 2 or not a.target[1].isdigit():
            raise ValueError('automatu notices close ID --by NAME (--done | --still-right | --ignored) "what, or why"')
        how = [k for k, v in (("done", a.done), ("still-right", a.still_right), ("ignored", a.ignored)) if v is not None]
        if len(how) != 1:
            raise ValueError("say one of --done, --still-right or --ignored, with what was done or why")
        note = {"done": a.done, "still-right": a.still_right, "ignored": a.ignored}[how[0]]
        n = close_notice(int(a.target[1]), how[0], note, a.by or "")
        print(f"notice {n['id']} on {n['box']} closed as {n['closed_how']} by {n['closed_by']}: {n['closed_note']}")
        return
    repo = repo_key(a.target[0]) if a.target else None
    if a.refresh:
        from .binding import all_bindings
        for b in all_bindings():
            if repo is None or b["repo"] == repo:
                r = refresh(b["repo"])
                print(f"worked out again for {b['repo']}: {r['added']} commits added, {r['closed']} notices closed by a tick")
    n = notices(repo, closed=5)
    print(f"{n['count']} boxes behind their code")
    for title, rows in (("behind", n["behind"]), ("in progress", n["progress"])):
        for x in rows:
            print(f"  [{x['id']}] {x['name']} > {x['box'].split(' > ')[-1]}  ({title}: {x['behind']} behind, {x['progress']} in progress)")
            for c in x["commits"]:
                if c["state"] != "ticked":
                    print(_commit_line(c))
    if n["closed"]:
        print("closed lately:")
        for x in n["closed"]:
            print(f"  [{x['id']}] {x['name']} > {x['box'].split(' > ')[-1]}  {x['closed_how']} by {x['closed_by']}: {x['closed_note']}")


def _export_showcase(a) -> None:
    from .showcase import export
    r = export(a.canvas, a.out, with_history=not a.newest_only)
    print(f"showcase of {', '.join(r['canvases'])}: {r['answers']} answers, {r['bytes'] / 1e6:.1f} MB in {r['file']}")
    for x in r["repos"]:
        print(f"  {x['name']} at {x['head']}, map {x['map']}")
    for p in r["problems"]:
        print("  left out: " + p)


def _ingest_showcase(a) -> None:
    from .showcase import ingest
    r = ingest(a.file)
    print(f"showcase made {r['made_at']} of {', '.join(r['canvases'])}: {r['answers']} answers loaded")


def _pass(a) -> None:
    import os
    from .passes import create_pass, list_passes, revoke_pass
    if a.pass_action == "create":
        r = create_pass(
            a.label,
            max_runs=a.runs,
            max_agent_runs=a.agent_runs,
            max_mcp_calls=a.mcp_calls,
            max_mcp_chars=a.mcp_chars,
            hours=a.hours,
        )
        print(
            f"demo pass for {r['label']}: {r['code']}  "
            f"({r['max_runs']} runs, {r['max_agent_runs']} agent, "
            f"{r['max_mcp_calls']} mcp/{r['max_mcp_chars']} chars, {r['ttl_hours']}h, hint {r['hint']})"
        )
        pub = (os.environ.get("AUTOMATU_PUBLIC_URL") or "<your-cloud-url>").rstrip("/")
        print(f"  share link: {pub}/?pass={r['code']}")
        print(f"  MCP endpoint: {pub}/mcp  (Authorization: Bearer {r['code']})")
    elif a.pass_action == "list":
        rows = list_passes()
        if not rows:
            print("no demo passes yet: automatu pass create --label \"Recruiter\"")
            return
        for r in rows:
            print(
                f"  {r['hint']}  {r['status']:9s}  {str(r['ttl_hours']) + 'h':>4s}  "
                f"{r['used_runs']}/{r['max_runs']} runs  "
                f"{r['used_agent_runs']}/{r['max_agent_runs']} agent  "
                f"{r['used_mcp_calls']}/{r['max_mcp_calls']} mcp ({r['used_mcp_chars']}/{r['max_mcp_chars']} ch)  "
                f"{r['label']}"
            )
    elif a.pass_action == "revoke":
        r = revoke_pass(a.code)
        print(f"revoked {r['hint']} ({r['label']})")


def _check_secrets(a) -> None:
    from .security_wall import scan_repo
    mode = "staged" if a.staged else ("pre-push" if a.pre_push else ("range" if a.rev_range else "all"))
    findings = scan_repo(a.repo, mode=mode, rev_range=a.rev_range)
    if findings:
        lines = "\n  ".join(f.format() for f in findings[:25])
        raise ValueError(f"security wall refused {len(findings)} finding(s):\n  {lines}")
    print(f"security wall clean ({mode})")


def _install_hooks(a) -> None:
    from .security_wall import install_hooks
    written = install_hooks(a.repo)
    for w in written:
        print(f"installed hook: {w}")


def _mcp(a) -> None:
    # stdout is the protocol from here on: nothing else may print to it.
    from .mcp_server import run
    run()


def _db(a) -> None:
    from . import localdb
    url = settings.get("database")
    if a.action == "create":
        print(f"made AutomatU's own database in {localdb.create(url)}, running on 127.0.0.1:{localdb.port()}")
    elif not localdb.made():
        raise RuntimeError("AutomatU has no database of its own on this PC yet: make it with 'automatu db create'")
    elif a.action == "start":
        if localdb.running():
            print("already running")
        else:
            localdb.start()
            print(f"running on 127.0.0.1:{localdb.port()}")
    elif a.action == "stop":
        print("stopped" if localdb.stop() else "it was not running")
    elif a.action == "backup":
        from . import backup
        localdb.wake(url)
        print(f"saved, read back and compared: {backup.make()}")
    elif a.action == "restore":
        _restore(a.file)
    else:
        state = f"running on 127.0.0.1:{localdb.port()}" if localdb.running() else "not running (it starts when something needs it)"
        used = "" if localdb.serves(url) else "\nAUTOMATU_DB_URL names another database, so AutomatU is not using this one"
        print(f"{state}\n{localdb.data()}{used}")


def _restore(file: str | None) -> None:
    from pathlib import Path

    from . import backup, localdb
    from .store import MIGRATIONS
    if not file:
        kept = "\n  ".join(str(f) for f in backup.kept())
        raise ValueError("say which backup: automatu db restore FILE" + (f"\n  {kept}" if kept else ""))
    f = Path(file)
    says = backup.about(f)
    if set(says["changes"]) - {m.name for m in MIGRATIONS.glob("*.sql")}:
        raise RuntimeError(f"that backup is of AutomatU {says['automatu']}, which keeps data in a way this version cannot read: automatu update, and then again")
    localdb.wake(settings.get("database"))
    print(f"what is there now is saved: {backup.make(keep=f)}", flush=True)
    backup.put_back(f)
    print(f"the data is as it was on {says['made'][:16].replace('T', ' ')}")


def _cards(a) -> None:
    import json
    from pathlib import Path

    from pydantic import ValidationError

    from . import planner
    from .models import LibraryCard
    if a.action == "list":
        print(json.dumps([c.model_dump(exclude={"id"}) for c in planner.cards()], indent=2, ensure_ascii=False))
        return
    try:
        cards = [LibraryCard(**c) for c in json.loads(Path(a.file).read_text(encoding="utf-8-sig"))]
    except (OSError, json.JSONDecodeError, TypeError, ValidationError) as e:
        raise ValueError(f"{a.file} is not a list of cards: {e}") from None
    r = planner.add_cards(cards)
    print(f"{r['added']} added, {r['updated']} brought up to date")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="automatu", description="Brings a project's sources together and aligns its code under its plan.")
    p.set_defaults(fn=_terminal)
    sub = p.add_subparsers(dest="cmd")
    from . import commands
    for c in commands.COMMANDS:
        if c.run is None or c.about == "inside":
            continue
        t = sub.add_parser(c.typed or c.name, help=c.does)
        if c.about:
            t.add_argument("about", nargs="*", metavar=c.about,
                           help=", ".join(commands.IDS) + ("; all when none is named" if c.alone else "") if c.about == "server" else
                           "the project's folder, this one when none is named, or sample for a small finished project" if c.about == "folder" else
                           "back, to return to the version before" if c.about == "version" else
                           "report, and what you were doing if you like, to send what is wrong to AutomatU's maker" if c.about == "report" else "one of those it lists when none is named")
        if c.alone:
            t.add_argument("--yes", action="store_true", help="answer its questions with yes")
        if c.name == "setup":
            t.add_argument("--folder", default="", help="where GitX, CanvasX Studio and AutomatU's own files go, instead of asking")
        t.set_defaults(fn=_command, command=c.name)
    for what, does in (("canvas", "the canvases linked in AutomatU, and the projects each one plans"), ("desk", "the desks you made, who sits there, and their flows"),
                       ("agentchat", "the agents' chats, in this window; for reading")):
        t = sub.add_parser(what, help=does)
        if what == "agentchat":
            t.add_argument("group", nargs="?", default="", help="the group to begin with")
        t.set_defaults(fn=_inside, what=what)
    b = sub.add_parser("bind", help="bind a repository to the canvas that plans it")
    b.add_argument("repo"); b.add_argument("canvas")
    b.add_argument("--totem", help="the totem on the canvas that is the plan")
    b.add_argument("--plan", help='the plan\'s name: every totem labelled <Totem plan="NAME"> is part of the plan')
    b.add_argument("--replace", action="store_true", help="change an existing binding")
    b.set_defaults(fn=_bind)
    s = sub.add_parser("sources", help="what AutomatU reads for a repository"); s.add_argument("repo"); s.set_defaults(fn=_sources)
    al = sub.add_parser("align", help="place a repository's regions under its plan"); al.add_argument("repo"); al.set_defaults(fn=_align)
    c = sub.add_parser("calibrate", help="set the placement numbers on the Harness canvas")
    c.add_argument("--write", action="store_true", help="write calibration.json")
    c.add_argument("--vote", action="store_true", help="tune the neighbours' vote on RAGX, check it on NoteX"); c.set_defaults(fn=_calibrate)
    v = sub.add_parser("serve", help="the map view, kept live")
    v.add_argument("--port", type=int, default=7790)
    v.add_argument("--no-watch", action="store_true", help="only show maps, do not make new ones")
    v.set_defaults(fn=_serve)
    g = sub.add_parser("agent", help="an agent answers for a repository, or steps down")
    g.add_argument("action", choices=("register", "leave")); g.add_argument("repo")
    g.add_argument("--agent", required=True, help="the agent's name, as it writes on the canvas")
    g.add_argument("--note", help="why, kept in the log")
    g.set_defaults(fn=_agent)
    sub.add_parser("agents", help="who answers for which repository").set_defaults(fn=_agents)
    n = sub.add_parser("notices", help="the boxes the code has moved past; close ID to close one")
    n.add_argument("target", nargs="*", help="a repository, or: close ID")
    n.add_argument("--refresh", action="store_true", help="work the notices out again first")
    n.add_argument("--by", help="who closes it")
    n.add_argument("--done", help="what was changed")
    n.add_argument("--still-right", dest="still_right", help="why the box's words still hold")
    n.add_argument("--ignored", help="closed because the user asked; say so")
    n.set_defaults(fn=_notices)
    sub.add_parser("mcp", help="AutomatU's MCP server over stdio, for agents on any platform (read-only)").set_defaults(fn=_mcp)
    ex = sub.add_parser("export-showcase", help="the page for the named canvases, scrubbed, as one file for a cloud AutomatU")
    ex.add_argument("--canvas", action="append", required=True, help="a canvas to show; give it again for more")
    ex.add_argument("--out", required=True, help="the file to write")
    ex.add_argument("--newest-only", action="store_true", help="keep only each repository's newest map, not the timeline's replay")
    ex.set_defaults(fn=_export_showcase)
    ing = sub.add_parser("ingest-showcase", help="load a showcase file as the one this AutomatU serves in cloud mode")
    ing.add_argument("file"); ing.set_defaults(fn=_ingest_showcase)
    ps = sub.add_parser("pass", help="manage one-time demo passes for the cloud showcase")
    ps_sub = ps.add_subparsers(dest="pass_action", required=True)
    ps_c = ps_sub.add_parser("create", help="create a demo pass code with run, agent, and MCP caps")
    ps_c.add_argument("--label", required=True, help="who this pass is for (e.g. 'Google Recruiter')")
    ps_c.add_argument("--runs", type=int, default=3, help="how many Knowledge Desk Ask queries this pass allows (default 3)")
    ps_c.add_argument("--agent-runs", type=int, default=3, help="how many Cloud Hex Agent questions this pass allows (default 3)")
    ps_c.add_argument("--mcp-calls", type=int, default=5, help="how many remote Showcase MCP calls this pass allows (default 5)")
    ps_c.add_argument("--mcp-chars", type=int, default=6000, help="total remote Showcase MCP characters allowed across calls (default 6000)")
    ps_c.add_argument("--hours", type=float, default=None, help="session unlock duration in hours from first use (default: 1h)")
    ps_c.set_defaults(fn=_pass)
    ps_sub.add_parser("list", help="list all demo passes and their usage").set_defaults(fn=_pass)
    ps_r = ps_sub.add_parser("revoke", help="revoke a demo pass by its code or hint")
    ps_r.add_argument("code", help="the full pass code or its AU-XXXX-**** hint")
    ps_r.set_defaults(fn=_pass)
    cd = sub.add_parser("cards", help="the Build Planner's cards")
    cd_sub = cd.add_subparsers(dest="action", required=True)
    cd_a = cd_sub.add_parser("add", help="add cards from a JSON list, or update the ones already there")
    cd_a.add_argument("file")
    cd_a.set_defaults(fn=_cards)
    cd_sub.add_parser("list", help="the cards, as that JSON").set_defaults(fn=_cards)
    d = sub.add_parser("db", help="AutomatU's own database on this PC, without Docker")
    d.add_argument("action", choices=("create", "start", "stop", "status", "backup", "restore"))
    d.add_argument("file", nargs="?", help="the backup to restore")
    d.set_defaults(fn=_db)
    cs = sub.add_parser("check-secrets", help="scan for secrets, real pass codes, and personal info")
    cs.add_argument("--repo", default=".", help="repository folder (default: current directory)")
    cs_grp = cs.add_mutually_exclusive_group()
    cs_grp.add_argument("--staged", action="store_true", help="scan staged git index changes and .gitx thoughts")
    cs_grp.add_argument("--pre-push", action="store_true", help="scan unpushed commits from git pre-push stdin")
    cs_grp.add_argument("--range", dest="rev_range", help="scan commits and blobs in a git revision range")
    cs_grp.add_argument("--all", action="store_true", help="scan all tracked files, HEAD message, and .gitx thoughts")
    cs.set_defaults(fn=_check_secrets)
    ih = sub.add_parser("install-hooks", help="install pre-commit and pre-push security-wall git hooks")
    ih.add_argument("--repo", default=".", help="repository folder (default: current directory)")
    ih.set_defaults(fn=_install_hooks)
    a = p.parse_args(argv)
    servers.programs_in_path()
    try:
        if a.fn not in (_mcp, _db, _check_secrets, _install_hooks) and (settings.home() / "update.json").is_file():
            from . import update
            if update.interrupted():                 # such as by the PC going off half way
                if not versions.this_one():          # the new version, started as it happened
                    raise RuntimeError("the change to this version was interrupted. Type automatu: that puts everything back as it was")
                update.recover(commands.Lines())
        if a.fn not in (_terminal, _command, _mcp, _db, _check_secrets, _install_hooks):  # these run before, or without, the database
            migrate()
        return a.fn(a) or 0
    except (RuntimeError, ValueError) as e:
        print("automatu: " + str(e), file=sys.stderr)
        return 1
    finally:
        close()


if __name__ == "__main__":
    sys.exit(main())
