"""Reads a File Fabric canvas through NoteX's running engine and turns it into
the plan's sections: every box (Area) with its address and its own words - its
name and the notes, texts and files directly inside it. A box inside a box is a
section of its own (t-7c9635839c).

Read when asked, never copied. The engine's address and token are taken from
NoteX's runtime file at each call and never stored (t-8c6a4dcf47).
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

NOTEX_RUNTIME = os.environ.get("NOTEX_RUNTIME", "E:/Coding CLI/Project NoteX/plugin/runtime.json")
NOTEX_DOWN = "NoteX's engine is not running: open NoteX in ter-manager and start it."


class NoteXDown(RuntimeError):
    """NoteX is not answering at all - unlike one canvas it cannot read, this
    stops a search across canvases instead of being skipped (t-868586c01b)."""


@dataclass
class Section:
    address: str
    totem: str | None
    name: str
    words: str
    cites: list[str] = field(default_factory=list)
    ticks: list[str] = field(default_factory=list)  # commits named on its "[x]" lines: the box is built (t-5f4103c65a)
    files: list[dict] = field(default_factory=list)  # {name, ref} of each file on it, as NoteX gives the ref (t-9be31d1f93)


@dataclass
class Canvas:
    name: str
    sections: list[Section]


def read_canvas_script(name: str) -> str:
    """The canvas as its totem script, the same text notex_read gives an agent."""
    return read_canvas_raw(name)["script"]


def read_canvas_raw(name: str) -> dict:
    """NoteX's answer for a canvas: its script, and whether it is an agent canvas."""
    j = _notex_get("/api/fabrics/" + urllib.parse.quote(name, safe="") + "/script")
    return {"script": j["script"], "agent": bool(j.get("agent"))}


def canvas_history(name: str) -> dict:
    """Every write NoteX kept for a canvas, newest first: time, writer and the
    totems added, changed, renamed and deleted (t-25f10ce5fd). An empty list
    when history was never switched on for it."""
    try:
        return _notex_get("/api/fabrics/" + urllib.parse.quote(name, safe="") + "/history")
    except RuntimeError as e:
        if "no-history" in str(e) or "never" in str(e).lower():
            return {"history": {"on": False}, "commits": []}
        raise


def read_canvas_at(name: str, when: str) -> dict:
    """The canvas's scripts as they stood at a moment (ISO time), from NoteX's
    history - read when asked, never copied."""
    return _notex_get("/api/fabrics/" + urllib.parse.quote(name, safe="") + "/script?when=" + urllib.parse.quote(when, safe=""))


def totem_ids(script: str) -> dict[str, str]:
    """Each totem's lasting id and its name, as NoteX writes them."""
    return {t.attrs["id"]: t.attrs.get("name", "") for t in _all(parse_script(script), "Totem") if t.attrs.get("id")}


def totem_plans(script: str) -> dict[str, str]:
    """Each labelled totem's name and the build plan its label names, as NoteX
    writes it: <Totem name="AutomatU Build Plan 2" plan="AutomatU"> (NoteX
    48e41d3, t-6270f1ab54). A totem with no label, or an empty one, is left out."""
    out = {}
    for t in _all(parse_script(script), "Totem"):
        plan = " ".join((t.attrs.get("plan") or "").split())
        if plan and t.attrs.get("name"):
            out[t.attrs["name"]] = plan
    return out


FILE_REF = re.compile(r"^(cv-[0-9a-f]{12})/([A-Za-z0-9_.-]{1,80})$")
CITED_FILE = re.compile(r"\[file:(cv-[0-9a-f]{12}/[A-Za-z0-9_.-]{1,80})\]")


def _file_of(n) -> dict:
    """A <File> as a box answer lists it: its file name and the ref NoteX gives it."""
    path = n.attrs.get("path") or n.attrs.get("name") or ""
    return {"name": re.split(r"[\\/]", path)[-1], "ref": n.attrs.get("ref") or ""}


def canvas_file(ref: str) -> dict:
    """The file a ref names, from NoteX, found by its ids only (t-434a6ce14f):
    {ref, canvas, name, mime, size, isImage, data (base64)}. An unknown ref, or
    one two canvases share, is NoteX's refusal, said as it said it."""
    m = FILE_REF.match((ref or "").strip())
    if not m:
        raise ValueError(f"{ref!r} is not a file ref: <canvas id>/<file id>, as NoteX gives it")
    return _notex_get("/api/files/" + m.group(1) + "/" + urllib.parse.quote(m.group(2), safe=""))


def _notex_get(path: str) -> dict:
    try:
        with open(NOTEX_RUNTIME, encoding="utf-8") as f:
            rt = json.load(f)
    except (OSError, ValueError):
        raise NoteXDown(NOTEX_DOWN)
    req = urllib.request.Request(rt["url"] + path, headers={"x-notex-token": rt["token"]})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message")
        except ValueError:
            msg = None
        raise RuntimeError(msg or "NoteX answered " + str(e.code))
    except urllib.error.URLError:
        raise NoteXDown(NOTEX_DOWN)


@dataclass
class Node:
    tag: str
    attrs: dict
    text: str = ""
    children: list["Node"] = field(default_factory=list)


_TOKEN = re.compile(r"<!\[CDATA\[([\s\S]*?)\]\]>|<!--[\s\S]*?-->|<(/?)([A-Za-z][A-Za-z0-9]*)((?:\s+[A-Za-z_:-]+=\"[^\"]*\")*)\s*(/?)>")
_ATTR = re.compile(r"([A-Za-z_:-]+)=\"([^\"]*)\"")


def parse_script(script: str) -> Node:
    """The script as a tree of nodes. Tags are NoteX's own (Canvas, Totem,
    SubTotem, Row, Column, Area, Note, Text, File, Link, Image, ScrollBox, Page)."""
    root = Node("Root", {})
    stack = [root]
    at = 0
    for m in _TOKEN.finditer(script):
        stack[-1].text += html.unescape(script[at:m.start()])
        at = m.end()
        if m.group(1) is not None:
            stack[-1].text += m.group(1)
            continue
        if not m.group(3):
            continue  # a comment
        close, tag, raw, self_close = m.group(2), m.group(3), m.group(4), m.group(5)
        if close:
            # Close back to the matching open tag; a stray close is ignored.
            tags = [n.tag for n in stack]
            if tag in tags[1:]:
                del stack[len(tags) - 1 - tags[::-1].index(tag):]
            continue
        node = Node(tag, {k: html.unescape(v) for k, v in _ATTR.findall(raw)})
        stack[-1].children.append(node)
        if not self_close:
            stack.append(node)
    stack[-1].text += html.unescape(script[at:])
    return root


# GitX ids written on a canvas - thought ids and commit hashes - are taken out of
# a section's words and given beside them, so alignment is judged by what the
# plan says, never by an id that names the answer (t-71b7c1ee34).
_THOUGHT_ID = re.compile(r"\bt-[0-9a-f]{10}\b")
_COMMIT_ID = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
# A hex citation an agent wrote on a canvas, and a totem's lasting id, are not
# GitX ids: kept whole, or the hex part of the totem id read as a commit hash
# and was cut out, leaving citations that point to no box (t-6408fcd85b).
_KEPT = re.compile(r"\[h:[^\]\n]*\]|\btm-[0-9a-f]{6,}\b")


def _set_aside(text: str) -> tuple[str, list[str]]:
    kept: list[str] = []

    def keep(m):
        kept.append(m.group(0))
        return f"\x00{len(kept) - 1}\x00"
    return _KEPT.sub(keep, text), kept


def _put_back(text: str, kept: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], text)


def without_ids(text: str) -> tuple[str, list[str]]:
    text, kept = _set_aside(text)
    # Thought ids first: the hex inside a thought id would read as a commit hash (t-d7f5f0b312).
    no_thoughts = _THOUGHT_ID.sub("", text)
    cites = list(dict.fromkeys(_THOUGHT_ID.findall(text) + _COMMIT_ID.findall(no_thoughts)))
    words = _COMMIT_ID.sub("", no_thoughts)
    words = re.sub(r"\(\s*[,;\s]*\)", "", words)
    words = re.sub(r"[ \t]+([,.;:)])", r"\1", words)
    words = re.sub(r"[ \t]{2,}", " ", words).strip()
    return _put_back(words, kept), cites


_CHECK = re.compile(r"(?:^|\s)[-*]\s*\[([ xX])\]")


def checklist_of(text: str) -> tuple[int, int]:
    """How many of a box's checklist lines ("- [x] ...", "- [ ] ...") are done,
    and how many there are: what says how far a plan box is built. A note's
    name can run onto its first line ("Built: - [ ] ..."), so a mark counts
    wherever a dash brings it, not only at a line's start."""
    marks = _CHECK.findall(text or "")
    return sum(1 for m in marks if m in "xX"), len(marks)


_LEFT = re.compile(r"(?:^|\s)[-*]\s*\[ \]\s*(.+?)(?=\s[-*]\s*\[[ xX]\]|\n|$)")


def unticked_of(text: str) -> list[str]:
    """The words of each "- [ ]" line, in order: what is still to do on a box.
    A mark counts wherever a dash brings it, as in checklist_of."""
    return [m.strip() for m in _LEFT.findall(text or "") if m.strip()]


def ticks_of(text: str) -> list[str]:
    """The commits named on a box's ticked lines ("- [x] ... (b439557)"): what
    says the box is built, and with which commit (t-5f4103c65a)."""
    out: list[str] = []
    for line in text.splitlines():
        if "[x]" in line.lower():
            line = _KEPT.sub("", line)   # a citation's totem id is no commit
            line = _THOUGHT_ID.sub("", line)
            out += _COMMIT_ID.findall(line)
            # A short hash can be all digits (2445954); in a tick's brackets it is still a commit.
            for inside in re.findall(r"\(([^()]*)\)", line):
                out += re.findall(r"\b\d{7,12}\b", inside)
    return list(dict.fromkeys(out))


def _clean(s: str) -> str:
    s = "\n".join(l.strip() for l in s.replace("\r\n", "\n").split("\n"))
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def _note_text(n: Node) -> str:
    return (n.attrs["name"] + ": " if n.attrs.get("name") else "") + _clean(n.text)


def sections(script: str) -> list[Section]:
    """Every box on the canvas as a section."""
    out: list[Section] = []

    def walk(node: Node, trail: list[str], totem: str | None) -> None:
        for c in node.children:
            if c.tag == "Totem":
                walk(c, [c.attrs.get("name", "") + " (totem)"], c.attrs.get("name"))
            elif c.tag == "SubTotem":
                walk(c, trail + [c.attrs.get("name", "") + " (sub-totem)"], totem)
            elif c.tag == "Area":
                name = c.attrs.get("name", "")
                own, files = [name], []
                for k in c.children:
                    if k.tag in ("Note", "Text"):
                        own.append(_note_text(k))
                    elif k.tag == "File":
                        own.append(k.attrs.get("path") or k.attrs.get("name") or "")
                        files.append(_file_of(k))
                    elif k.tag in ("Row", "Column"):
                        # Layout only: what a row inside a box holds is still the box's own.
                        own += [_note_text(g) for g in k.children if g.tag in ("Note", "Text")]
                        files += [_file_of(g) for g in k.children if g.tag == "File"]
                text = "\n".join(x for x in own if x)
                words, cites = without_ids(text)
                out.append(Section(address=" > ".join(trail + [name]), totem=totem, name=name, words=words, cites=cites,
                                   ticks=ticks_of(text), files=[f for f in files if f["ref"]]))
                walk(c, trail + [name], totem)
            else:
                walk(c, trail, totem)  # Canvas, Row, Column: layout, not a place

    walk(parse_script(script), [], None)
    return out


def canvas_links(script: str) -> list[tuple[str, str, str]]:
    """Every link on the canvas as (totem, from, to), its ends as written:
    a name or path inside the totem, or a whole address into another one."""
    out = []
    for t in _all(parse_script(script), "Totem"):
        for l in _all(t, "Link"):
            out.append((t.attrs.get("name", ""), l.attrs.get("from", ""), l.attrs.get("to", "")))
    return out


def read_canvas(name: str) -> Canvas:
    return Canvas(name=name, sections=sections(read_canvas_script(name)))


def tree(script: str) -> list[dict]:
    """The canvas as the map view walks it: totems, their sub-totems and boxes,
    boxes inside boxes, and the notes, texts and files on each - with the links
    each totem draws between its boxes, as written ("Box > Note")."""
    def item(n: Node) -> dict:
        edited = n.attrs.get("edited") == "by the user" or n.attrs.get("owner") == "user"
        if n.tag == "File":
            # An agent canvas gives back its scripts as written: a <File> there has
            # no id and no kind, only the path or name it was written with. Its
            # file on the canvas is found by that name (see views._with_pictures).
            path = n.attrs.get("path") or n.attrs.get("name") or ""
            file = re.split(r"[\\/]", path)[-1]
            image = n.attrs.get("kind") == "image"
            return {"type": "file", "label": "Image" if image else "File", "id": n.attrs.get("id", ""),
                    "image": image, "file": file, "name": re.sub(r"\.png$", "", file, flags=re.I), "text": "", "edited": edited}
        return {"type": n.tag.lower(), "label": n.tag, "name": n.attrs.get("name", "") if n.tag == "Note" else "",
                "text": _clean(n.text), "edited": edited}

    def fill(node: Node, owner: dict, links: list) -> None:
        for c in node.children:
            if c.tag == "Area":
                box = {"kind": "box", "name": c.attrs.get("name", ""), "items": [], "boxes": []}
                owner["boxes"].append(box)
                fill(c, box, links)
            elif c.tag == "SubTotem" and owner["kind"] == "totem":
                sub = {"kind": "sub", "name": c.attrs.get("name", ""), "text": "", "items": [], "boxes": []}
                owner["subs"].append(sub)
                fill(c, sub, links)
            elif c.tag in ("Note", "Text", "File"):
                it = item(c)
                if owner["kind"] in ("totem", "sub") and c.tag == "Text":
                    owner["text"] = (owner["text"] + "\n\n" if owner["text"] else "") + it["text"]
                else:
                    owner["items"].append(it)
            elif c.tag == "Link":
                links.append([c.attrs.get("from", ""), c.attrs.get("to", "")])
            else:
                fill(c, owner, links)  # Row, Column: layout only

    out = []
    for t in _all(parse_script(script), "Totem"):
        totem = {"kind": "totem", "name": t.attrs.get("name", ""), "owner": t.attrs.get("owner", ""),
                 "text": "", "items": [], "boxes": [], "subs": [], "links": []}
        fill(t, totem, totem["links"])
        out.append(totem)
    return out


IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
_DATA_URL = re.compile(r"^data:(image/[a-z+]+);base64,(.*)$", re.S)
_files_seen: dict[str, tuple[int, dict]] = {}


def _canvas_dir(name: str) -> str:
    """Where File Fabric keeps a canvas: NoteX's workspace, read at each call
    and never stored (t-8c6a4dcf47)."""
    try:
        with open(NOTEX_RUNTIME, encoding="utf-8") as f:
            data_dir = json.load(f)["dataDir"]
        with open(os.path.join(data_dir, "config.json"), encoding="utf-8") as f:
            workspace = json.load(f).get("workspace")
    except (OSError, ValueError, KeyError):
        raise NoteXDown(NOTEX_DOWN)
    if not workspace:
        raise RuntimeError("NoteX has no File Fabric workspace yet.")
    if not name or os.path.basename(name) != name or name in (".", ".."):
        raise ValueError("not a canvas name: " + repr(name))
    return os.path.join(workspace, name)


def canvas_files(name: str) -> dict[str, dict]:
    """The files on a canvas by id - name, size, and whether the image has a
    file in sources/ or only a data URL inside fabric.json. Only these facts
    are kept, by fabric.json's modified time; the pictures are read when asked."""
    p = os.path.join(_canvas_dir(name), "fabric.json")
    mt = os.stat(p).st_mtime_ns
    seen = _files_seen.get(p)
    if seen and seen[0] == mt:
        return seen[1]
    with open(p, encoding="utf-8") as f:
        state = json.load(f)
    out = {}
    for x in state.get("files") or []:
        def num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        out[str(x.get("id"))] = {"name": x.get("name") or "", "image": bool(x.get("isImage")),
                                 "w": num(x.get("imageWidth")), "h": num(x.get("imageHeight"))}
    _files_seen[p] = (mt, out)
    return out


def canvas_image(name: str, file_id: str) -> tuple[bytes, str] | None:
    """One image on a canvas, read where File Fabric keeps it: its copy in the
    fabric's sources/, else the data URL in fabric.json. Never copied
    (t-94fa849705); found by its id, and a name with a folder in it is never
    read from sources/ (t-8a3b5b9f93)."""
    f = canvas_files(name).get(file_id)
    if not f or not f["image"]:
        return None
    d = _canvas_dir(name)
    fname, ext = f["name"], os.path.splitext(f["name"])[1].lower()
    if fname and os.path.basename(fname) == fname and ext in IMAGE_TYPES:
        src = os.path.join(d, "sources", fname)
        if os.path.isfile(src):
            with open(src, "rb") as fh:
                return fh.read(), IMAGE_TYPES[ext]
    with open(os.path.join(d, "fabric.json"), encoding="utf-8") as fh:
        state = json.load(fh)
    x = next((x for x in state.get("files") or [] if str(x.get("id")) == file_id), None)
    m = _DATA_URL.match((x or {}).get("imageDataUrl") or "")
    if not m or m.group(1) not in IMAGE_TYPES.values():
        return None
    import base64
    return base64.b64decode(m.group(2)), m.group(1)


def _all(node: Node, tag: str) -> list[Node]:
    found = []
    for c in node.children:
        if c.tag == tag:
            found.append(c)
        else:
            found += _all(c, tag)
    return found
