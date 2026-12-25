"""What the map view's page reads, put together from the sources when asked
(t-87c7947c95) - nothing here is stored.

canvases_view: every canvas the user added, as a tree of totems,
sub-totems, boxes and their notes, read live from NoteX.

code_view: a repository's newest map, with what the traffic search reads for
each region - its plan box's words, and the messages and decisions of the
commits whose lines are in it - read live from GitX. A repository's GitX read
is kept in memory for the HEAD it was made at, so asking again before the next
commit does not run git blame again (t-8958a38540).
"""
from __future__ import annotations

import hashlib
import json
import threading
from urllib.parse import quote

from .binding import all_bindings, plan_name, plan_sections, plan_totems
from .maps import head_of, latest_map, map_by_id
from .profile import live_thoughts
from .sources.canvas import canvas_files, read_canvas_raw, sections, tree
from .sources.gitx import Repo, read_repo

_repos: dict[str, tuple[str, Repo]] = {}
_lock = threading.Lock()


def _repo(key: str) -> Repo:
    head = head_of(key)
    with _lock:
        hit = _repos.get(key)
        if hit and hit[0] == head:
            return hit[1]
    repo = read_repo(key)
    with _lock:
        _repos[key] = (head, repo)
    return repo


def canvases_view() -> dict:
    """Every canvas the user added (box 24), bound to a repository or not."""
    from .canvases import added
    by_canvas: dict[str, list[dict]] = {c: [] for c in added()}
    bound: dict[str, list[dict]] = {}
    for b in all_bindings():
        if b["canvas"] in by_canvas:
            by_canvas[b["canvas"]].append({"repo": b["repo"], "name": b["repo"].split("/")[-1], "totem": b["totem"],
                                           "plan": b.get("plan"), "plan_totems": [b["totem"]] if b["totem"] else []})
            bound.setdefault(b["canvas"], []).append(b)
    out = []
    for name, repos in sorted(by_canvas.items()):
        try:
            raw = read_canvas_raw(name)
        except RuntimeError as e:
            out.append({"name": name, "agent": False, "totems": [], "repos": repos, "error": str(e)})
            continue
        # Each repository's plan as the canvas labels it now: every totem of it (t-6270f1ab54).
        for r, b in zip(repos, bound.get(name, [])):
            r["plan"] = plan_name(b, raw["script"])
            r["plan_totems"] = sorted(plan_totems(b, raw["script"]) or [])
        totems = tree(raw["script"])
        _with_pictures(name, totems)
        out.append({"name": name, "agent": raw["agent"], "totems": totems, "repos": repos})
    return {"canvases": out}


def canvas_version(canvas: dict) -> str:
    """A canvas's version: a hash of everything the page is sent for it, so it
    changes with any word, box, link, picture or repository on it (box 50,
    t-899140d3da)."""
    body = {k: v for k, v in canvas.items() if k not in ("version", "same")}
    return hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def only_changed(view: dict, have: str = "") -> dict:
    """The canvases with their versions; one the page already holds at its
    version, said in have as {"name": "version"}, is sent as its name and
    version alone, marked same, as the page keeps it (box 50)."""
    try:
        held = json.loads(have) if have else {}
    except ValueError:
        held = {}
    if not isinstance(held, dict):
        held = {}
    out = []
    for c in view.get("canvases") or []:
        v = canvas_version(c)
        if held.get(c.get("name")) == v:
            out.append({"name": c.get("name"), "version": v, "same": True})
        else:
            out.append({**{k: x for k, x in c.items() if k != "same"}, "version": v})
    return {**view, "canvases": out}


def _with_pictures(canvas: str, totems: list[dict]) -> None:
    """Each image on the canvas gets the address the page shows it from and its
    proportions, so the board is laid out before any picture arrives."""
    try:
        files = canvas_files(canvas)
    except (OSError, ValueError, RuntimeError):
        return

    # A file written by an agent has no id in its script, only its name - and a
    # canvas holds one file per name in sources/ (NoteX refuses a second one).
    by_name = {f["name"]: fid for fid, f in files.items() if f["name"]}

    def walk(node: dict) -> None:
        for it in node.get("items", []):
            if it.get("type") == "file" and not it.get("id") and it.get("file") in by_name:
                it["id"] = by_name[it["file"]]
                it["image"] = files[it["id"]]["image"]
                if it["image"]:
                    it["label"] = "Image"
            f = files.get(it.get("id", "")) if it.get("image") else None
            if f and f["image"]:
                it["src"] = "/api/canvas-image?canvas=" + quote(canvas, safe="") + "&id=" + quote(it["id"], safe="")
                if f["w"] and f["h"]:
                    it["ratio"] = f"{f['w']:g} / {f['h']:g}"
        for k in node.get("boxes", []) + node.get("subs", []):
            walk(k)

    for t in totems:
        walk(t)


def code_view(repo_key: str, run: int | None = None) -> dict | None:
    """The newest map, or with run an earlier one - shown with the plan's words
    as they stood when it was made, from the canvas history (t-25f10ce5fd).
    An earlier map's regions are read at HEAD; those gone since are counted."""
    m = map_by_id(repo_key, run) if run else latest_map(repo_key)
    if not m:
        return None
    b = next((x for x in all_bindings() if x["repo"] == m["run"]["repo"]), None)
    words = {}
    if b:
        try:
            if run:
                from .sources.canvas import read_canvas_at
                from .timeline import utc
                script = read_canvas_at(m["run"]["canvas"], utc(m["run"]["made_at"]))["script"]
                words = {s.address: s.words for s in sections(script)}
            else:
                script = read_canvas_raw(b["canvas"])["script"]
                words = {s.address: s.words for s in plan_sections(b, sections(script), script)}
        except RuntimeError:
            words = {}
    repo = _repo(m["run"]["repo"])
    live = live_thoughts(repo.thoughts)
    regions, commits, thoughts = {}, {}, {}
    for r in repo.regions:
        regions[r.id] = {"file": r.file, "name": r.name, "lines": [r.start, r.end],
                         "commits": [sha for sha, _ in r.commits], "thoughts": [t for t in r.thoughts if t in live],
                         "cites": len(r.cites)}
        for sha, _ in r.commits:
            if sha in repo.commits:
                commits[sha] = [repo.commits[sha].date, repo.commits[sha].text]
        for t in regions[r.id]["thoughts"]:
            thoughts[t] = live[t].text
    # A region of an earlier map that is gone from HEAD is still shown, drawn
    # from its id (file::name), with no lines, commits or thoughts of its own now.
    gone = [p["region"] for p in m["places"] if p["region"] not in regions]
    for rid in gone:
        file, _, name = rid.partition("::")
        regions[rid] = {"file": file, "name": name, "lines": [0, 0], "commits": [], "thoughts": [], "cites": 0, "gone": True}
    return {**m, "words": {a: words.get(a, "") for a in m["run"]["sections"]},
            "regions": regions, "commits": commits, "thoughts": thoughts, "gone": len(gone)}
