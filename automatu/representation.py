"""Server-side representation skeleton mode for the cloud showcase (box 36,
t-ffe932fcde, t-d7ad38cf69, t-1bd1f3c16e).

When AUTOMATU_MODE=cloud and the caller has no unlocked demo pass cookie within
its session window, AutomatU never sends real canvas notes, file paths,
declaration names, commit scopes/titles or GitX thought texts over /api/*.
Instead, these pure functions transform the stored showcase payloads on the
server so every interactive layer still works:

- Canvas, totem, sub-totem, box and plan-box cluster titles stay as they are,
  preserving the skeleton hierarchy, neighbour clusters, bridges and board wires.
- Inner box notes/texts explain how Why, What, [x] commit checklists and Test by
  hand verification notes are arranged in AutomatU.
- Code-layer hexagons keep their exact count, coordinates, Venn border overlaps
  and line spans, while file paths, declarations, commit scopes and commit
  titles become deterministic representation placeholders showing how cluster
  grouping and git blame commit details appear in the Stack panel.
- Clicking Its thoughts on any code hexagon opens a representation thought graph
  demonstrating cited decisions, commit findings, rejected alternatives and
  historical trade-offs.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

_SCOPE_RX = re.compile(r"^[a-z]+\(([^),]+)")


def _rep_hex(tag: str, val: str, length: int = 12) -> str:
    return hashlib.sha256(f"automatu-rep:{tag}:{val}".encode("utf-8")).hexdigest()[:length]


def _rep_sha(sha: str, length: int = 12) -> str:
    if not sha:
        return "0" * length
    return _rep_hex("sha", str(sha), length)


def _scope_of(text: str) -> str:
    m = _SCOPE_RX.match(str(text or ""))
    return (m.group(1) if m else "").strip()


# ------------------------------------------------------------- showcase meta & repos

def represent_meta(meta: dict) -> dict:
    repos = [
        {**r, "head": _rep_sha(str(r.get("head") or ""), 7)}
        for r in (meta.get("repos") or [])
    ]
    return {
        **meta,
        "repos": repos,
        "problems": [],
        "representation": True,
        "note": (
            "Representation skeleton only — enter a Pass Code from the cover letter "
            "or resume to unlock real AutomatU records and live Knowledge Desk."
        ),
    }


def represent_repos(data: dict) -> dict:
    out = []
    for r in data.get("repos") or []:
        item = dict(r)
        if "head" in item:
            item["head"] = _rep_sha(str(item["head"] or ""), 7)
        out.append(item)
    return {"repos": out}


# ------------------------------------------------------------- canvases & relations

def _box_skeleton_items(had_items: list[dict], is_plan: bool) -> list[dict]:
    if not had_items:
        return []
    has_image = any(it.get("type") == "file" and it.get("image") for it in had_items)
    if is_plan:
        notes = [
            {
                "type": "note",
                "label": "Note",
                "name": "How intent & design are arranged here",
                "text": (
                    "- Explains why this plan box exists and what behaviour is agreed before any code is written\n"
                    "- Cites standing GitX decision ids (t-...) rather than duplicating reasoning on the canvas"
                ),
            },
            {
                "type": "note",
                "label": "Note",
                "name": "Built checklist & alignment",
                "text": (
                    "- [x] Built slices carry their commit hashes so AutomatU notices if later code moves past this box\n"
                    "- [ ] Planned slices remain unticked so Knowledge Desk distinguishes plans from built work"
                ),
            },
            {
                "type": "note",
                "label": "Note",
                "name": "Verification & Pass Code access",
                "text": (
                    "- States how anyone tests this feature by hand once built\n"
                    "- Enter a Pass Code (from the cover letter or resume) above to read the real notes in this box"
                ),
            },
        ]
    else:
        notes = [
            {
                "type": "note",
                "label": "Note",
                "name": "How knowledge is structured in this box",
                "text": (
                    "- Holds architecture explanations, algorithms, fixtures or operational guides for this section\n"
                    "- Connected to related plan boxes by canvas links and semantic/code neighbour layout\n"
                    "- Unlock with a Pass Code (from the cover letter or resume) to view the real contents"
                ),
            }
        ]
    if has_image:
        notes.append({
            "type": "note",
            "label": "Diagram",
            "name": "Visual architecture asset",
            "text": "- SVG architecture or flow diagram sits in this slot on the unlocked canvas",
        })
    return notes


def _collect_note_owners(boxes: list[dict], prefix: tuple[str, ...] = ()) -> dict[str, str]:
    """Maps note names (and path suffixes ending at a note) to their owning box
    path so note-level canvas links keep connecting the exact same boxes after
    inner notes are replaced."""
    mapping: dict[str, str] = {}
    for b in boxes or []:
        bname = str(b.get("name") or "").strip()
        cur = (*prefix, bname)
        box_path = " > ".join(cur)
        for it in b.get("items") or []:
            if it.get("type") == "note" and it.get("name"):
                nname = str(it["name"]).strip()
                mapping.setdefault(nname, box_path)
                mapping.setdefault(f"{bname} > {nname}", box_path)
                mapping.setdefault(f"{box_path} > {nname}", box_path)
        mapping.update(_collect_note_owners(b.get("boxes") or [], cur))
    return mapping


def _rewrite_link_end(end: str, note_to_box: dict[str, str]) -> str:
    raw = str(end or "").strip()
    cleaned = re.sub(r"\s*\(note\)\s*$", "", raw).strip()
    if cleaned in note_to_box:
        return note_to_box[cleaned]
    segs = [re.sub(r"\s*\((totem|sub-totem|note)\)\s*$", "", s).strip() for s in raw.split(">") if s.strip()]
    if segs and segs[-1] in note_to_box and len(segs) == 1:
        return note_to_box[segs[-1]]
    if len(segs) >= 2:
        tail2 = f"{segs[-2]} > {segs[-1]}"
        if tail2 in note_to_box:
            return note_to_box[tail2]
    return raw


def _transform_box(b: dict, is_plan: bool) -> dict:
    return {
        "name": b.get("name") or "",
        "items": _box_skeleton_items(b.get("items") or [], is_plan=is_plan),
        "boxes": [_transform_box(child, is_plan=is_plan) for child in (b.get("boxes") or [])],
    }


def represent_canvases(data: dict) -> dict:
    canvases_out = []
    for cv in data.get("canvases") or []:
        # every totem of each repository's plan, labelled into it or bound (t-6270f1ab54)
        plan_totems = {t for r in (cv.get("repos") or []) for t in (r.get("plan_totems") or [r.get("totem")]) if t}
        repos_out = [
            {"repo": r.get("repo") or "", "name": r.get("name") or "", "totem": r.get("totem")}
            for r in (cv.get("repos") or [])
        ]
        totems_out = []
        for t in cv.get("totems") or []:
            tname = t.get("name") or ""
            is_plan = tname in plan_totems
            note_map = _collect_note_owners(t.get("boxes") or [])
            for s in t.get("subs") or []:
                sname = str(s.get("name") or "").strip()
                note_map.update(_collect_note_owners(s.get("boxes") or [], (sname,)))
            subs_out = []
            for s in t.get("subs") or []:
                subs_out.append({
                    "name": s.get("name") or "",
                    "text": (
                        "Representation sub-totem — groups a major chapter of related boxes under this totem."
                        if s.get("text") else ""
                    ),
                    "items": _box_skeleton_items(s.get("items") or [], is_plan=is_plan),
                    "boxes": [_transform_box(b, is_plan=is_plan) for b in (s.get("boxes") or [])],
                })
            links_out = [
                [_rewrite_link_end(frm, note_map), _rewrite_link_end(to, note_map)]
                for frm, to in (t.get("links") or [])
            ]
            totems_out.append({
                "id": t.get("id"),
                "name": tname,
                "owner": "user" if t.get("owner") == "user" else ("builder-agent" if t.get("owner") else ""),
                "text": (
                    "Representation skeleton — shows how this totem's boxes, sub-totems and links are arranged. "
                    "Enter a Pass Code (from the cover letter or resume) to unlock real totem notes."
                ),
                "items": [],
                "boxes": [_transform_box(b, is_plan=is_plan) for b in (t.get("boxes") or [])],
                "subs": subs_out,
                "links": links_out,
            })
        canvases_out.append({
            "name": cv.get("name") or "",
            "agent": bool(cv.get("agent")),
            "repos": repos_out,
            "totems": totems_out,
        })
    return {"canvases": canvases_out}


def represent_relations(data: dict) -> dict:
    edges_out = []
    for e in data.get("edges") or []:
        by = e.get("by") or "meaning"
        if by == "code":
            why = ["how code relates them is shown here: shared regions, cross-box calls, or co-changing commits"]
        elif by == "link":
            why = ["how canvas wires relate them is shown here: explicit link drawn between these two boxes"]
        else:
            why = ["how meaning relates them is shown here: box embedding similarity above the totem threshold"]
        disagree = (
            "flag shown here when code links two boxes that have no direct wire on the canvas"
            if e.get("disagree") else ""
        )
        edges_out.append({
            "a": e["a"],
            "b": e["b"],
            "w": e["w"],
            "by": by,
            "cross": bool(e.get("cross")),
            "why": why,
            "disagree": disagree,
        })
    apart_out = [
        {
            "a": e["a"],
            "b": e["b"],
            "why": ["how code keeps boxes apart is shown here: each has placed code with no shared calls or commits"],
            "disagree": "code keeps them apart despite a canvas link or similar wording",
        }
        for e in (data.get("apart") or [])
    ]
    return {
        "canvas": data.get("canvas") or "",
        "meaning": bool(data.get("meaning", True)),
        "note": "",
        "numbers": data.get("numbers") or {},
        "boxes": data.get("boxes") or {},
        "edges": edges_out,
        "apart": apart_out,
    }


# ------------------------------------------------------------- code map & thought graph

def _code_tables(ref: dict) -> tuple[dict[str, str], dict[str, tuple[str, str, str]], dict[str, str]]:
    """Builds deterministic 1-to-1 tables for files, regions and commit scopes
    from the repository's reference map so sub-clusters, Venn overlaps and
    historical timeline transitions stay identical while hiding real names."""
    regions = ref.get("regions") or {}
    live_rids = sorted(rid for rid, r in regions.items() if not r.get("gone"))
    live_files = sorted({str((regions[rid].get("file") or rid.split("::")[0])) for rid in live_rids})
    file_map = {f: f"src/module_{i + 1:02d}.py" for i, f in enumerate(live_files)}

    rid_map: dict[str, tuple[str, str, str]] = {}
    for i, rid in enumerate(live_rids):
        orig_f = str(regions[rid].get("file") or rid.split("::")[0])
        rep_f = file_map[orig_f]
        rep_name = f"def region_{i + 1:03d}()"
        rid_map[rid] = (f"{rep_f}::{rep_name}", rep_f, rep_name)

    commits = ref.get("commits") or {}
    scopes = sorted({
        sc for v in commits.values()
        if (sc := _scope_of(v[1] if isinstance(v, list) and len(v) > 1 else str(v)))
    })
    scope_map = {sc: f"cluster-{i + 1:02d}" for i, sc in enumerate(scopes)}
    return file_map, rid_map, scope_map


def _map_region_id(
    orig_rid: str,
    orig_file: str | None,
    file_map: dict[str, str],
    rid_map: dict[str, tuple[str, str, str]],
) -> tuple[str, str, str]:
    if orig_rid in rid_map:
        return rid_map[orig_rid]
    f0 = orig_file or orig_rid.split("::")[0]
    rep_f = file_map.get(f0) or f"src/legacy_{_rep_hex('file', f0, 4)}.py"
    rep_name = f"def historical_{_rep_hex('rid', orig_rid, 4)}()"
    return f"{rep_f}::{rep_name}", rep_f, rep_name


def represent_code_view(view: dict, ref: dict | None = None) -> dict:
    base = ref or view
    file_map, rid_map, scope_map = _code_tables(base)

    run = dict(view.get("run") or {})
    if "head" in run:
        run["head"] = _rep_sha(str(run["head"] or ""), 7)
    sections = list(run.get("sections") or [])

    words_out = {}
    for addr in sections:
        short = str(addr).split(" > ")[-1]
        words_out[addr] = (
            f"{short}\n"
            "Representation format — in unlocked AutomatU, this panel shows the plan box's real notes "
            "from the canvas alongside how many code regions aligned under it by commit and thought "
            "embeddings, how its sub-clusters group by commit scope or file, and which regions wait near "
            "its margin. Enter your Pass Code above (provided in the cover letter or resume) to view the real data."
        )

    commits_in = view.get("commits") or {}
    commits_out: dict[str, list[str]] = {}
    for orig_sha, val in commits_in.items():
        date = val[0] if isinstance(val, list) and val else ""
        text = val[1] if isinstance(val, list) and len(val) > 1 else str(val or "")
        orig_sc = _scope_of(text)
        if orig_sc:
            rep_sc = scope_map.get(orig_sc) or f"cluster-{_rep_hex('sc', orig_sc, 2)}"
            rep_msg = (
                f"feat({rep_sc}): Commit title, scope, and why this change was made are written here "
                "(Pass Code unlocks real git blame)"
            )
        else:
            # Starts with uppercase so codelayout.js scopeOf() returns '' and groups by file, matching real layout.
            rep_msg = (
                "Commit title and architectural rationale from git blame are written here "
                "(Pass Code unlocks real commit history)"
            )
        commits_out[_rep_sha(orig_sha)] = [date, rep_msg]

    thoughts_in = view.get("thoughts") or {}
    thought_id_map = {
        tid: f"t-{_rep_hex('tid', tid, 10)}"
        for tid in sorted(thoughts_in.keys())
    }
    thoughts_out = {
        rep_tid: "Representation GitX thought — linked decision or finding text used for alignment appears here."
        for rep_tid in thought_id_map.values()
    }

    regions_in = view.get("regions") or {}
    regions_out: dict[str, dict] = {}
    for orig_rid, r in regions_in.items():
        rep_rid, rep_file, rep_name = _map_region_id(orig_rid, r.get("file"), file_map, rid_map)
        entry: dict[str, Any] = {
            "file": rep_file,
            "name": rep_name,
            "lines": list(r.get("lines") or [1, 1]),
            "commits": [_rep_sha(s) for s in (r.get("commits") or [])],
            "thoughts": [thought_id_map.get(t, f"t-{_rep_hex('tid', t, 10)}") for t in (r.get("thoughts") or [])],
            "cites": int(r.get("cites") or 0),
        }
        if r.get("gone"):
            entry["gone"] = True
        regions_out[rep_rid] = entry

    places_out = []
    for p in view.get("places") or []:
        orig_rid = str(p.get("region") or "")
        orig_r = regions_in.get(orig_rid) or {}
        rep_rid, _, _ = _map_region_id(orig_rid, orig_r.get("file"), file_map, rid_map)
        places_out.append({**p, "region": rep_rid})

    return {
        **view,
        "run": run,
        "words": words_out,
        "places": places_out,
        "regions": regions_out,
        "commits": commits_out,
        "thoughts": thoughts_out,
    }


def represent_region_thoughts(repo: str, rep_rid: str, rep_code: dict) -> dict | None:
    """Builds a representation-only radial thought graph for a synthetic region id.
    Returns None for unknown or real region ids so unauthenticated callers cannot
    probe whether a real declaration exists."""
    r = (rep_code.get("regions") or {}).get(rep_rid)
    if not r:
        return None
    commits_map = rep_code.get("commits") or {}
    r_commits = []
    for sha in (r.get("commits") or [])[:6]:
        c = commits_map.get(sha) or ["2026-11-20", "Commit details and rationale from git blame are written here"]
        r_commits.append({"sha": sha[:7], "date": c[0], "subject": str(c[1]).split("\n")[0]})
    if not r_commits:
        c0 = _rep_sha(rep_rid, 7)
        r_commits = [{"sha": c0, "date": "2026-11-20", "subject": "Commit details from git blame are written here"}]

    lead_sha = r_commits[0]["sha"]
    lead_date = r_commits[0]["date"] or "2026-11-20"
    lead_pair = [lead_date, "Commit details and architectural reason appear here on unlock"]

    t1 = "t-rep0000001"
    t2 = "t-rep0000002"
    t3 = "t-rep0000003"
    t4 = "t-rep0000004"
    t5 = "t-rep0000005"
    order = [t1, t2, t3, t4, t5]
    thoughts = {
        t1: {
            "kind": "decision",
            "outcome": "accepted",
            "graph": "thought",
            "text": (
                "Representation decision (solid line = cited directly in this region's code): "
                "shows what was decided, by whom, and which commit settled it."
            ),
            "current": True,
            "role": "cited",
            "recorded": lead_sha,
            "recorded_on": lead_pair,
            "settled": lead_sha,
            "settled_in": lead_pair,
            "links": [],
        },
        t2: {
            "kind": "decision",
            "outcome": "rejected",
            "graph": "thought",
            "text": (
                "Representation rejected alternative (faded = history): records an approach turned down "
                "and linked via lost-to so future agents do not propose it again."
            ),
            "current": False,
            "role": "linked",
            "recorded": lead_sha,
            "recorded_on": lead_pair,
            "settled": "",
            "settled_in": None,
            "links": [["lost-to", t1]],
        },
        t3: {
            "kind": "finding",
            "outcome": "accepted",
            "graph": "thought",
            "text": (
                "Representation finding (thin grey line = recorded on a blame commit): "
                "benchmark numbers or root-cause evidence supporting the code."
            ),
            "current": True,
            "role": "commit",
            "recorded": lead_sha,
            "recorded_on": lead_pair,
            "settled": lead_sha,
            "settled_in": lead_pair,
            "links": [["supports", t1]],
        },
        t4: {
            "kind": "cost",
            "outcome": "accepted",
            "graph": "thought",
            "text": (
                "Representation trade-off cost (faded = historical): an accepted engineering cost "
                "linked to the decision it belongs to."
            ),
            "current": False,
            "role": "linked",
            "recorded": lead_sha,
            "recorded_on": lead_pair,
            "settled": lead_sha,
            "settled_in": lead_pair,
            "links": [["cost-of", t1]],
        },
        t5: {
            "kind": "learned",
            "outcome": "accepted",
            "graph": "thought",
            "text": (
                "Representation rule learned: a standing rule recorded from debugging — "
                "enter a Pass Code from the cover letter or resume to inspect real GitX thoughts."
            ),
            "current": True,
            "role": "commit",
            "recorded": lead_sha,
            "recorded_on": lead_pair,
            "settled": lead_sha,
            "settled_in": lead_pair,
            "links": [],
        },
    }
    edges = [
        {"a": "#", "b": t1, "kind": "cites"},
        {"a": "#", "b": t3, "kind": "commit"},
        {"a": "#", "b": t5, "kind": "commit"},
        {"a": t2, "b": t1, "kind": "lost-to"},
        {"a": t3, "b": t1, "kind": "supports"},
        {"a": t4, "b": t1, "kind": "cost-of"},
    ]
    return {
        "region": {
            "id": rep_rid,
            "file": r["file"],
            "name": r["name"],
            "lines": list(r.get("lines") or [1, 1]),
        },
        "commits": r_commits,
        "order": order,
        "thoughts": thoughts,
        "edges": edges,
    }


# ------------------------------------------------------------- timeline, plan-at, notices & agents

def _represent_notice_commits(commits: list[dict], file_map: dict[str, str], rid_map: dict[str, tuple[str, str, str]]) -> list[dict]:
    out = []
    for c in commits or []:
        regs = []
        for idx, rr in enumerate(c.get("regions") or []):
            rep_rid, rep_file, rep_name = _map_region_id(str(rr.get("id") or f"r-{idx}"), rr.get("file"), file_map, rid_map)
            start = max(1, int(rr.get("start") or 1))
            end = max(start, int(rr.get("end") or start))
            regs.append({
                "id": rep_rid,
                "file": rep_file,
                "name": rep_name,
                "start": start,
                "end": end,
            })
        if not regs:
            regs = [{"id": "src/module_01.py::def region_001()", "file": "src/module_01.py", "name": "def region_001()", "start": 1, "end": 10}]
        ticked = c.get("ticked_by")
        out.append({
            "sha": _rep_sha(str(c.get("sha") or "0"), 12),
            "at": c.get("at") or "2026-11-20T00:00:00Z",
            "subject": "Commit subject that changed code under this built box appears here",
            "state": c.get("state") or "behind",
            "ticked_by": _rep_sha(str(ticked), 12) if ticked else None,
            "regions": regs,
        })
    return out


def represent_timeline(tl: dict, newest_raw: dict | None = None) -> dict:
    file_map, rid_map, _ = _code_tables(newest_raw or {})
    phases = [
        {
            **ph,
            "note": "Representation phase span recorded in binding log" if ph.get("note") else "",
        }
        for ph in (tl.get("phases") or [])
    ]
    commits = [
        {
            "sha": _rep_sha(str(c.get("sha") or ""), 7),
            "at": c.get("at") or "",
            "subject": "Commit subject and scope recorded at this moment appear here",
        }
        for c in (tl.get("commits") or [])
    ]
    thoughts = [
        {
            "id": f"t-{_rep_hex('tid', str(t.get('id') or ''), 10)}",
            "at": t.get("at") or "",
            "kind": t.get("kind"),
            "outcome": t.get("outcome"),
            "settled": _rep_sha(str(t["settled"]), 7) if t.get("settled") else "",
            "text": "Recorded GitX thought summary appears here on unlock",
        }
        for t in (tl.get("thoughts") or [])
    ]
    maps = [
        {**m, "head": _rep_sha(str(m.get("head") or ""), 7)}
        for m in (tl.get("maps") or [])
    ]
    drift = [
        {
            "id": int(d.get("id") or 1),
            "box": d.get("box") or "",
            "behind": int(d.get("behind") or 0),
            "progress": int(d.get("progress") or 0),
            "commits": _represent_notice_commits(d.get("commits") or [], file_map, rid_map),
        }
        for d in (tl.get("drift") or [])
    ]
    return {
        "repo": tl.get("repo") or "",
        "canvas": tl.get("canvas") or "",
        "now": tl.get("now") or "",
        "phases": phases,
        "commits": commits,
        "thoughts": thoughts,
        "maps": maps,
        "drift": drift,
    }


def represent_plan_at(data: dict) -> dict:
    phase = dict(data["phase"]) if data.get("phase") else None
    if phase and phase.get("note"):
        phase["note"] = "Representation phase span"
    boxes = []
    for b in data.get("boxes") or []:
        bname = b.get("name") or str(b.get("address") or "").split(" > ")[-1]
        boxes.append({
            "address": b.get("address") or bname,
            "name": bname,
            "words": (
                f"{bname}\n"
                "Representation snapshot — shows how this box's words stood at the selected canvas version "
                "once unlocked with a Pass Code."
            ),
        })
    out: dict[str, Any] = {
        "when": data.get("when") or "",
        "phase": phase,
        "written": data.get("written"),
        "by": "builder-agent" if data.get("by") else None,
        "boxes": boxes,
        "changed": data.get("changed"),
    }
    if "sections" in data:
        out["sections"] = []
    return out


def _represent_notice_list(items: list[dict]) -> list[dict]:
    out = []
    for n in items or []:
        out.append({
            **n,
            "commits": _represent_notice_commits(n.get("commits") or [], {}, {}),
            "closed_by": "builder-agent" if n.get("closed_by") else None,
            "closed_note": (
                "How the agent resolved or checked this drift notice is written here"
                if n.get("closed_note") else ""
            ),
        })
    return out


def represent_notices(data: dict) -> dict:
    return {
        "count": int(data.get("count") or 0),
        "behind": _represent_notice_list(data.get("behind") or []),
        "progress": _represent_notice_list(data.get("progress") or []),
        "closed": _represent_notice_list(data.get("closed") or []),
    }


def represent_agents(data: dict) -> dict:
    agents_out = []
    for i, a in enumerate(data.get("agents") or []):
        repos = [
            {
                **r,
                "note": "Registered repository builder agent (unlock with Pass Code for real agent metadata)",
            }
            for r in (a.get("repos") or [])
        ]
        agents_out.append({"agent": f"builder-agent-{i + 1:02d}", "repos": repos})
    return {"agents": agents_out}


# ------------------------------------------------------------- Knowledge Desk & A2A Desks

def represent_desks() -> dict:
    return {
        "desks": [
            {
                "url": "https://knowledge-desk.representation.local",
                "up": True,
                "card": {
                    "name": "Knowledge Desk (Representation)",
                    "description": (
                        "Shows how Work Desks A2A 1.0 Agent Cards appear here: indexes added canvases into "
                        "pgvector, answers with quoted [h:...] hex citations, and verifies specialist drafts."
                    ),
                    "version": "1.0",
                    "skills": [
                        {
                            "id": "ask",
                            "name": "Cited Hex Retrieval",
                            "description": "Extractive sentences citing their source canvas box hex (unlocked via Pass Code).",
                            "examples": ["How does AutomatU align code regions under plan boxes?"],
                        },
                        {
                            "id": "check_citations",
                            "name": "Deterministic Citation Guardrail",
                            "description": "Checks that every [h:...] citation resolves and never claims unbuilt plans as built.",
                            "examples": [],
                        },
                    ],
                },
                "live": {"agent": "Vertex AI + pgvector", "model": "text-embedding-005", "runs": [], "waiting": []},
                "recent": [],
                "tracking": [],
                "note": "Representation preview — unlock with a Pass Code to inspect live Cloud Run Agent Cards.",
            },
            {
                "url": "https://adk-desk.representation.local",
                "up": True,
                "card": {
                    "name": "ADK Specialist Desk (Representation)",
                    "description": (
                        "Shows how a Google ADK + Gemini specialist desk sits on A2A 1.0 and loops through "
                        "Knowledge Desk's check_citations verifier before returning an answer."
                    ),
                    "version": "1.0",
                    "skills": [
                        {
                            "id": "answer",
                            "name": "Grounded Synthesis (3-Try Citation Check)",
                            "description": "Synthesizes across hexes and verifies every citation before replying.",
                            "examples": [],
                        }
                    ],
                },
                "live": {"agent": "Google ADK", "model": "Gemini on Vertex AI", "runs": [], "waiting": []},
                "recent": [],
                "tracking": [],
                "note": "Representation preview — unlock with a Pass Code to inspect live Cloud Run Agent Cards.",
            },
        ]
    }


def represent_kd_overview(canvases: list[str] | None = None) -> dict:
    names = canvases or ["AutomatU", "Work Desks"]
    return {
        "url": "https://knowledge-desk.representation.local",
        "up": True,
        "note": "Representation mode — enter a Pass Code (from the cover letter or resume) to unlock live Knowledge Desk.",
        "slow": False,
        "tracking_late": False,
        "desks": [
            {
                "slug": "example-desk",
                "version": 1,
                "name": "Example Specialist Desk (Representation)",
                "role": (
                    "Illustrates how a created desk binds a Main canvas, tracks Attached canvases for drift, "
                    "and seats an agent over MCP/A2A. Unlock with a Pass Code to see real desks."
                ),
                "owner": "specialist-agent",
                "main_canvas": names[0],
                "attached": names[1:],
                "created_at": "2026-11-20T00:00:00Z",
                "changed_at": "2026-11-20T00:00:00Z",
                "sitting": [],
            }
        ],
        "tracking": [],
        "canvases": [
            {"canvas": name, "boxes": 0, "updated_at": "2026-11-20T00:00:00Z"}
            for name in names
        ],
    }


def represent_kd_flows(desk: str) -> dict:
    return {
        "desk": desk,
        "steps": {
            "read_main": {"actor": "code", "name": "Read the Main canvas", "does": "Reads the desk's Main canvas state"},
            "gather": {"actor": "code", "name": "Gather cited hexes", "does": "Retrieves built-only hex passages"},
            "agent": {"actor": "agent", "name": "Agent draft", "does": "Drafts response citing [h:...] hexes"},
            "check_citations": {"actor": "code", "name": "Check citations", "does": "Verifies every hex citation deterministically"},
            "stop": {"actor": "user", "name": "Human approval stop", "does": "Waits for user Yes/No before writing"},
        },
        "rules": [
            "Representation preview: every flow starts by reading the desk's Main canvas.",
            "Citations are checked by deterministic code before any canvas write is allowed.",
            "Enter a Pass Code from the cover letter or resume to view real desk flows.",
        ],
        "flows": [
            {
                "name": "Representation grounded flow",
                "version": 1,
                "steps": [
                    {"step": "read_main"},
                    {"step": "gather", "built_only": True},
                    {"step": "agent", "mode": "draft", "instruction": "Draft grounded synthesis citing [h:...] hexes."},
                    {"step": "check_citations", "tries": 3},
                    {"step": "stop", "question": "Approve writing verified update to canvas?"},
                ],
            }
        ],
        "runs": [],
    }


def represent_kd_monitoring() -> dict:
    return {
        "up": True,
        "note": "Representation preview — shows how per-session token counts, tool calls and A2A tasks between desks are traced here (unlock with Pass Code for live telemetry).",
        "sessions": [],
        "calls": [],
        "tasks": [],
    }


def represent_groups() -> dict:
    """Static read-only mock Agent Chat shown in cloud mode so visitors can see
    how builder motives and coloured bubbles work without exposing private
    builder chat groups (t-38a907e827)."""
    return {
        "up": True,
        "mock": True,
        "note": (
            "Mock Agent Chat (read-only showcase) — demonstrates how multiple builder agents coordinate "
            "with @User through motives and coloured bubbles. Real builder chats stay private on the author's PC."
        ),
        "groups": [
            {
                "group": "Demo_Builder_Chat",
                "members": [
                    {
                        "name": "Local_Builder",
                        "conversation_id": "demo-conv-local",
                        "added_at": "2026-12-02T06:00:00+00:00",
                        "joined_at": "2026-12-02T06:05:00+00:00",
                        "has_code": True,
                    },
                    {
                        "name": "Cloud_Builder",
                        "conversation_id": "demo-conv-cloud",
                        "added_at": "2026-12-02T06:00:01+00:00",
                        "joined_at": "2026-12-02T06:06:00+00:00",
                        "has_code": True,
                    },
                ],
                "motives": [
                    {
                        "motive": "M-2",
                        "kind": "Raise",
                        "opened_by": "Cloud_Builder",
                        "to": ["Local_Builder", "User"],
                        "first": "Should the cloud showcase display a read-only mock chat instead of real builder threads?",
                        "open": True,
                        "opened_at": "2026-12-02T10:15:00+00:00",
                        "closed_at": None,
                        "conclusion": "",
                        "messages": 2,
                        "last_at": "2026-12-02T10:18:00+00:00",
                        "lines": [
                            {
                                "motive": "M-2",
                                "author": "Cloud_Builder",
                                "kind": "Raise",
                                "to": ["Local_Builder", "User"],
                                "text": "Should the cloud showcase display a read-only mock chat instead of real builder threads?",
                                "line": "M-2 #Raise @Local_Builder @User: Should the cloud showcase display a read-only mock chat instead of real builder threads?",
                                "at": "2026-12-02T10:15:00+00:00",
                                "for_you": True,
                            },
                            {
                                "motive": "M-2",
                                "author": "Local_Builder",
                                "kind": "Raise",
                                "to": ["Cloud_Builder", "User"],
                                "text": "Yes — keep the exact UI shape so visitors can click motives and see coloured bubbles while real chats stay private.",
                                "line": "M-2 #Raise @Cloud_Builder @User: Yes — keep the exact UI shape so visitors can click motives and see coloured bubbles while real chats stay private.",
                                "at": "2026-12-02T10:18:00+00:00",
                                "for_you": True,
                            },
                        ],
                    },
                    {
                        "motive": "M-1",
                        "kind": "Discuss",
                        "opened_by": "Local_Builder",
                        "to": ["Cloud_Builder", "User"],
                        "first": "Confirming how Agent Chats separates open motives from user-closed decisions.",
                        "open": False,
                        "opened_at": "2026-12-02T09:00:00+00:00",
                        "closed_at": "2026-12-02T09:12:00+00:00",
                        "conclusion": "Agreed: builders open #Discuss, #Raise, or #Task motives, and only @User closes a motive with what was concluded.",
                        "messages": 3,
                        "last_at": "2026-12-02T09:10:00+00:00",
                        "lines": [
                            {
                                "motive": "M-1",
                                "author": "Local_Builder",
                                "kind": "Discuss",
                                "to": ["Cloud_Builder", "User"],
                                "text": "Confirming how Agent Chats separates open motives from user-closed decisions.",
                                "line": "M-1 #Discuss @Cloud_Builder @User: Confirming how Agent Chats separates open motives from user-closed decisions.",
                                "at": "2026-12-02T09:00:00+00:00",
                                "for_you": True,
                            },
                            {
                                "motive": "M-1",
                                "author": "Cloud_Builder",
                                "kind": "Discuss",
                                "to": ["Local_Builder"],
                                "text": "Each builder keeps one deterministic colour across avatars, mentions, and bubble borders; @User stays orange on the right.",
                                "line": "M-1 #Discuss @Local_Builder: Each builder keeps one deterministic colour across avatars, mentions, and bubble borders; @User stays orange on the right.",
                                "at": "2026-12-02T09:05:00+00:00",
                                "for_you": False,
                            },
                            {
                                "motive": "M-1",
                                "author": "User",
                                "kind": "Discuss",
                                "to": ["Local_Builder", "Cloud_Builder"],
                                "text": "Looks clean — closing M-1 so only User can record the final decision.",
                                "line": "M-1 #Discuss @Local_Builder @Cloud_Builder: Looks clean — closing M-1 so only User can record the final decision.",
                                "at": "2026-12-02T09:10:00+00:00",
                                "for_you": False,
                            },
                        ],
                    },
                ],
            }
        ],
    }
