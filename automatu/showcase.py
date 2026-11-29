"""The cloud showcase (t-0e91824235): AutomatU's page for the canvases the user
chooses, worked out on the user's PC and served read-only from Cloud Run.

On Cloud Run there is no NoteX, no git repository and no GitX, so the cloud
AutomatU cannot work its answers out (t-fb53874e90). Instead `automatu
export-showcase` asks the same functions the page's API asks - the canvases,
their relations, each bound repository's newest code map, its timeline, its
regions' thought graphs, the notices and the agents - and writes their answers
to one JSON file. Before writing, every answer is scrubbed: a repository's
folder becomes its name, and other local paths, email addresses and phone
numbers become placeholders; the Resume and rules canvases are refused
outright - the rules Knowledge Desk's export-showcase holds to (t-cb98c3f832).
`automatu ingest-showcase` checks the file again and loads it into the
showcase_answer table, and in cloud mode the page's routes answer from there.

Each earlier map is kept as what it has of its own, and put back together with
the newest map when the timeline asks for it; the plan is kept at each version
the timeline lists. What a showcase cannot answer - the plan at any other
moment, images from File Fabric's folder, the Add canvas and link sheets - is
said plainly.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERSION = 1
FORBIDDEN_CANVASES = frozenset({"resume", "ruling test"})

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Ten digits standing alone: a thought id such as t-0123456789 is not a phone number.
_PHONE = re.compile(r"(?:\+91[\s-]?\d{5}[\s-]?\d{5}|(?<![\w-])\d{10}(?![\w-]))")
# A drive path such as E:\ter-manager\... or C:/Users/..., and home folders.
_PRIVATE_PATH = re.compile(r"(?i)(?<![A-Za-z])[A-Z]:[\\/][^\s\"'<>|]*|/Users/[^/\s\"']+|~/\.(?:claude|gemini)[^\s\"']*")
# Real demo pass codes must never appear in a showcase snapshot (t-32334b88e9, t-98063763ac).
_REAL_PASS = re.compile(r"\bAU-(?!XXXX-XXXX\b)[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}-[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}\b")

EMAIL_MARK, PHONE_MARK, PATH_MARK, PASS_MARK = "[email]", "[phone]", "[local path]", "AU-XXXX-XXXX"


# ------------------------------------------------------------- keys

def key(kind: str, *parts: str) -> str:
    """The table key of one answer: 'canvases', 'code|Project AutomatU', ..."""
    return "|".join((kind, *parts))


# ------------------------------------------------------------- the privacy rules

def refused_canvas(name: str) -> str | None:
    if name.strip().lower() in FORBIDDEN_CANVASES:
        return f"canvas {name!r} holds personal or rules data and cannot go in a public showcase"
    return None


def _strings(x: Any, at: str = ""):
    if isinstance(x, str):
        yield at, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(k, at)
            yield from _strings(v, f"{at}.{k}" if at else str(k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{at}[{i}]")


def privacy_problems(snapshot: dict) -> list[str]:
    """Everything in a snapshot that must not go public; empty when clean."""
    problems: list[str] = []
    canvases = snapshot.get("canvases") or []
    if not canvases:
        problems.append("a showcase needs at least one canvas")
    for c in canvases:
        if why := refused_canvas(c):
            problems.append(why)
    for k, body in (snapshot.get("answers") or {}).items():
        for c in FORBIDDEN_CANVASES:
            if k.lower().endswith("|" + c):
                problems.append(f"{k}: an answer about a refused canvas")
        seen: set[str] = set()
        for at, s in _strings(body):
            for what, rx in (("an email address", _EMAIL), ("a phone number", _PHONE), ("a private local path", _PRIVATE_PATH), ("a demo pass code", _REAL_PASS)):
                if what not in seen and rx.search(s):
                    seen.add(what)
                    problems.append(f"{k} at {at or '(top)'}: contains {what}")
    return problems


class Scrubber:
    """Turns a repository's folder into its name everywhere, then any other
    local path, email address or phone number into a placeholder."""

    def __init__(self, repos: dict[str, str]):
        # Longest first, so a folder inside another is named before its parent.
        pairs: list[tuple[str, str]] = []
        for folder, name in repos.items():
            for f in {folder, folder.replace("/", "\\")}:
                pairs.append((f, name))
            parent = folder.rsplit("/", 1)[0]
            if parent and parent != folder:
                for p in {parent + "/", parent + "\\", parent.replace("/", "\\") + "\\"}:
                    pairs.append((p, ""))
        pairs.sort(key=lambda p: -len(p[0]))
        self._folders = [(re.compile(re.escape(f), re.I), n) for f, n in pairs]

    def text(self, s: str) -> str:
        for rx, name in self._folders:
            s = rx.sub(name.replace("\\", "\\\\"), s)
        s = _REAL_PASS.sub(PASS_MARK, s)
        s = _EMAIL.sub(EMAIL_MARK, s)
        s = _PHONE.sub(PHONE_MARK, s)
        return _PRIVATE_PATH.sub(PATH_MARK, s)

    def __call__(self, x: Any) -> Any:
        if isinstance(x, str):
            return self.text(x)
        if isinstance(x, dict):
            return {self.text(k) if isinstance(k, str) else k: self(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self(v) for v in x]
        return x


# ------------------------------------------------------------- export, on the user's PC

def _json(x: Any) -> Any:
    from fastapi.encoders import jsonable_encoder
    return jsonable_encoder(x)


def _no_images(totems: list[dict]) -> None:
    """Images are read from File Fabric's folder, which the cloud has not got:
    the hex keeps its label and loses its address."""
    def walk(node: dict) -> None:
        for it in node.get("items", []):
            it.pop("src", None)
        for k in node.get("boxes", []) + node.get("subs", []):
            walk(k)
    for t in totems:
        walk(t)


HEAD_PARTS = ("regions", "commits", "thoughts")


def past_part(view: dict) -> dict:
    """What an earlier map has of its own: an earlier map's regions, commits and
    thoughts are read at HEAD, the same as the newest map's, so only its
    placements, the plan's words then, and the regions gone since are kept."""
    part = {k: v for k, v in view.items() if k not in HEAD_PARTS}
    part["regions_gone"] = {rid: r for rid, r in view["regions"].items() if r.get("gone")}
    return part


def past_view(part: dict, newest: dict) -> dict:
    """An earlier map as the page asks for it, from its own part and the newest map."""
    view = {k: v for k, v in part.items() if k != "regions_gone"}
    view.update({k: newest[k] for k in HEAD_PARTS})
    view["regions"] = {**newest["regions"], **part.get("regions_gone", {})}
    return view


def build(canvases: list[str], *, with_nets: bool = True, with_history: bool = True) -> dict:
    """The showcase of the named canvases and the repositories bound to them,
    scrubbed. Raises ValueError for a refused or unknown canvas. With history,
    every earlier map is kept too, for the timeline's replay (t-a6d44609ab)."""
    from .binding import all_bindings
    from .canvases import added
    from .maps import mapped_repos
    from .models import AgentsAnswer, NoticesAnswer, Timeline
    from .notices import agents, notices
    from .relations import relations
    from .thoughtnet import region_net
    from .timeline import plan_at, timeline
    from .views import _repo, canvases_view, code_view

    chosen = list(dict.fromkeys(c.strip() for c in canvases if c.strip()))
    if not chosen:
        raise ValueError("name at least one canvas: --canvas NAME")
    for c in chosen:
        if why := refused_canvas(c):
            raise ValueError(why)
    have = set(added())
    if missing := [c for c in chosen if c not in have]:
        raise ValueError("not canvases in AutomatU: " + ", ".join(missing))

    bound = [b for b in all_bindings() if b["canvas"] in chosen]
    newest = {r["repo"]: r for r in mapped_repos()}
    repos = [b["repo"] for b in bound if b["repo"] in newest]
    names: dict[str, str] = {}
    for r in repos:
        n = r.replace("\\", "/").rstrip("/").split("/")[-1]
        while n in names.values():
            n += " (2)"
        names[r] = n

    answers: dict[str, Any] = {}
    problems: list[str] = []
    answers[key("repos")] = {"repos": [newest[r] for r in repos]}
    view = [c for c in canvases_view()["canvases"] if c["name"] in chosen]
    for c in view:
        c["repos"] = [x for x in c["repos"] if x["repo"] in names]
        _no_images(c["totems"])
        if c.get("error"):
            problems.append(f"canvas {c['name']}: {c['error']}")
    answers[key("canvases")] = {"canvases": view}
    for c in chosen:
        try:
            answers[key("relations", c)] = relations(c)
        except RuntimeError as e:
            problems.append(f"relations of {c}: {e}")

    merged = {"count": 0, "behind": [], "progress": [], "closed": []}
    for r in repos:
        code = code_view(r)
        if code:
            answers[key("code", r)] = code
        try:
            tl = Timeline.model_validate(timeline(r)).model_dump(mode="json")
            answers[key("timeline", r)] = tl
        except (RuntimeError, ValueError) as e:
            tl = None
            problems.append(f"timeline of {names[r]}: {e}")
        if with_history and tl and code:
            for m in tl["maps"]:
                if m["id"] != code["run"]["id"] and (past := code_view(r, m["id"])):
                    answers[key("code-at", r, str(m["id"]))] = past_part(past)
            # The page asks for the plan only at the versions the timeline lists.
            for when in dict.fromkeys(v for ph in tl["phases"] for v in ph["versions"]):
                try:
                    answers[key("plan-at", r, when)] = plan_at(r, when)
                except (RuntimeError, ValueError) as e:
                    problems.append(f"the plan of {names[r]} at {when}: {e}")
        if with_nets and code:
            repo = _repo(r)
            for rid in code["regions"]:
                net = region_net(repo, rid)
                if net:
                    answers[key("region-thoughts", r, rid)] = net
        n = NoticesAnswer.model_validate(notices(r)).model_dump(mode="json")
        merged["count"] += n["count"]
        for k in ("behind", "progress", "closed"):
            merged[k] += n[k]
    answers[key("notices")] = merged
    ag = []
    for a in AgentsAnswer.model_validate({"agents": agents()}).model_dump(mode="json")["agents"]:
        a["repos"] = [x for x in a["repos"] if x["repo"] in names]
        if a["repos"]:
            ag.append(a)
    answers[key("agents")] = {"agents": ag}

    # Keys name repositories by their folder until now; the scrub renames both.
    scrub = Scrubber(names)
    answers = {scrub.text(k): scrub(_json(v)) for k, v in answers.items()}
    snap = {
        "version": VERSION,
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "canvases": chosen,
        "repos": [{"name": names[r], "head": str(newest[r]["head"]), "map": newest[r]["id"]} for r in repos],
        "problems": problems,
        "answers": answers,
    }
    if left := privacy_problems(snap):
        raise ValueError("the scrubbed showcase still holds private data:\n  " + "\n  ".join(left[:20]))
    return snap


def export(canvases: list[str], out: str, *, with_history: bool = True) -> dict:
    snap = build(canvases, with_history=with_history)
    p = Path(out)
    p.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"file": str(p), "bytes": p.stat().st_size, "answers": len(snap["answers"]),
            "canvases": snap["canvases"], "repos": snap["repos"], "problems": snap["problems"]}


# ------------------------------------------------------------- ingest and serve, in the cloud

def ingest(path: str) -> dict:
    """Checks a showcase file and makes it the one the cloud serves."""
    from .store import db
    snap = json.loads(Path(path).read_text(encoding="utf-8"))
    if snap.get("version") != VERSION:
        raise ValueError(f"a showcase of version {snap.get('version')!r}, not {VERSION}: export it again")
    if problems := privacy_problems(snap):
        raise ValueError("refused - the showcase holds private data:\n  " + "\n  ".join(problems[:20]))
    meta = {k: snap[k] for k in ("version", "made_at", "canvases", "repos", "problems")}
    conn = db()
    with conn.transaction():
        conn.execute("DELETE FROM showcase_answer")
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO showcase_answer (key, body) VALUES (%s, %s::jsonb)",
                            [(k, json.dumps(v, ensure_ascii=False)) for k, v in snap["answers"].items()]
                            + [("_meta", json.dumps(meta, ensure_ascii=False))])
    return {**meta, "answers": len(snap["answers"])}


def answer(k: str) -> str | None:
    """One stored answer as JSON text, or None when the showcase has not got it."""
    from .store import db
    row = db().execute("SELECT body::text FROM showcase_answer WHERE key = %s", (k,)).fetchone()
    return row[0] if row else None
