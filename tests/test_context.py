"""What an agent can ask (t-5fece0836c): boxes and repositories found by the
names an agent would use, and every tool of the MCP server only reads."""
import asyncio

import pytest

from automatu import context
from automatu.sources.canvas import sections


def secs():
    body = "".join(f'<Area name="{n}"><Note name="n">words of {n}</Note></Area>'
                   for n in ("12. The plan in time", "13. Notices and agents", "14. Typed data", "Test by hand"))
    return sections(f'<Canvas name="C"><Totem name="P">{body}</Totem></Canvas>')


def test_a_box_is_found_by_address_name_number_or_a_word_only_it_has():
    s = secs()
    assert context.match_box(s, "P (totem) > 14. Typed data").name == "14. Typed data"
    assert context.match_box(s, "13. notices and agents").name == "13. Notices and agents", "any case"
    assert context.match_box(s, "13").name == "13. Notices and agents", "a box's number"
    assert context.match_box(s, "typed").name == "14. Typed data", "a word only it holds"
    with pytest.raises(ValueError, match="no box called"):
        context.match_box(s, "nothing like it")
    with pytest.raises(ValueError, match="could be any of"):
        context.match_box(s, "t")  # in several names: say which, never guess


def test_a_repository_is_named_by_its_folder_or_path(monkeypatch):
    monkeypatch.setattr(context, "all_bindings", lambda: [{"repo": "E:/Coding CLI/Project AutomatU", "canvas": "AutomatU"}])
    assert context.resolve_repo("project automatu") == "E:/Coding CLI/Project AutomatU"
    assert context.resolve_repo("E:\\Coding CLI\\Project AutomatU\\") == "E:/Coding CLI/Project AutomatU"
    assert context.resolve_repo(None) is None
    with pytest.raises(ValueError, match="bound: Project AutomatU"):
        context.resolve_repo("Nope")


def test_every_tool_of_the_mcp_server_only_reads_and_answers_in_a_typed_shape():
    from automatu.mcp_server import server
    tools = asyncio.run(server.list_tools())
    assert sorted(t.name for t in tools) == ["agents", "box", "canvases", "find", "notices", "outline", "shelf", "since"]
    for t in tools:
        assert t.annotations.read_only_hint and not t.annotations.destructive_hint, t.name
        assert t.output_schema, f"{t.name} answers in a typed shape"


def test_a_hex_names_the_totem_by_its_lasting_id(monkeypatch):
    script = ('<Canvas name="C"><Totem id="tm-abc" name="Plan"><Area name="3. Map"><Note name="n">w</Note></Area></Totem>'
              '<Totem name="Notes"><Area name="Loose"><Note name="n">w</Note></Area></Totem></Canvas>')
    s = sections(script)
    h = context.hex_of("C", script, s[0])
    assert (h.ref, h.totem_id, h.totem, h.box) == ("h:C/tm-abc/3. Map", "tm-abc", "Plan", "3. Map")
    assert context.hex_of("C", script, s[1]).ref == "h:C/Notes/Loose", "a totem with no lasting id is named"


def test_the_shelf_gives_every_box_of_any_canvas_with_its_hex(monkeypatch):
    script = '<Canvas name="R"><Totem id="tm-r1" name="Skills"><Area name="Python"><Note name="n">Built APIs (t-0123456789)</Note></Area><Area name="SQL"><Note name="n">joins</Note></Area></Totem></Canvas>'
    monkeypatch.setattr(context, "read_canvas_script", lambda c: script)
    monkeypatch.setattr(context, "all_bindings", lambda: [])  # a canvas no repository is bound to
    import automatu.canvases as canvases
    monkeypatch.setattr(canvases, "is_added", lambda c: c == "R")  # the user added it
    a = context.shelf("R")
    assert [b.hex.ref for b in a.boxes] == ["h:R/tm-r1/Python", "h:R/tm-r1/SQL"]
    assert a.maps == [] and all(b.regions == [] and b.plans == [] for b in a.boxes)
    assert "Built APIs" in a.boxes[0].words
    with pytest.raises(ValueError, match="name a canvas"):
        context.shelf(" ")


def test_since_a_map_needs_a_map_that_exists(monkeypatch):
    class Row:
        def fetchone(self):
            return None

    class DB:
        def execute(self, *a):
            return Row()
    import automatu.store as store
    monkeypatch.setattr(store, "db", lambda: DB())
    with pytest.raises(ValueError, match="there is no map 7"):
        context.since(map=7)
    with pytest.raises(ValueError, match="a moment"):
        context.since()


def test_a_canvas_the_user_did_not_add_is_not_served(monkeypatch):
    import automatu.canvases as canvases
    monkeypatch.setattr(canvases, "is_added", lambda c: False)
    monkeypatch.setattr(canvases, "added", lambda: ["AutomatU"])
    monkeypatch.setattr(context, "read_canvas_script", lambda c: pytest.fail("a canvas not added is never read"))
    with pytest.raises(ValueError, match="'Secret' is not in AutomatU.*in AutomatU now: AutomatU"):
        context.shelf("Secret")
    with pytest.raises(ValueError, match="not in AutomatU"):
        context.box_context("1", canvas="Secret")


def test_a_decision_names_the_later_thought_that_superseded_it():
    from types import SimpleNamespace as T
    from automatu.models import Decision
    thoughts = {"t-new": T(id="t-new", links=[{"type": "supersedes", "to": "t-old"}, {"type": "refines", "to": "t-other"}]),
                "t-old": T(id="t-old", links=[]), "t-other": T(id="t-other", links=None)}
    assert context._superseded(thoughts) == {"t-old": "t-new"}, "only supersedes counts, not refines"
    assert Decision(id="t-x", kind="decision", outcome="accepted", settled_in="abc1234", text="x").superseded_by is None


# ------------------------------------------------------------- a canvas as a table of contents (t-ad3042d1cc)

def _canvas(versions: str, notes_totem: str, notes: str = "x", v3: str | None = None) -> str:
    v = "".join(f'<Area name="{n}"><Note name="n">{w}</Note></Area>' for n, w in versions)
    if v3:
        v += f'<Area name="V3"><Note name="n">{v3}</Note></Area>'
    return (f'<Canvas name="R"><Totem id="tm-v" name="Versions">{v}</Totem>'
            f'<Totem id="tm-n" name="{notes_totem}"><Area name="Loose"><Note name="n">{notes}</Note></Area></Totem></Canvas>')


def _history(monkeypatch):
    """A made-up canvas whose history is, oldest first: both totems added; V2
    reworded; the notes totem renamed; V3 added. Newest first, as NoteX gives it."""
    after = {
        "T1": _canvas([("V1", "one"), ("V2", "two, first")], "Old notes"),
        "T2": _canvas([("V1", "one"), ("V2", "two")], "Old notes"),
        "T3": _canvas([("V1", "one"), ("V2", "two")], "Notes"),
        "T4": _canvas([("V1", "one"), ("V2", "two")], "Notes", v3="three"),
    }
    commits = [
        {"commit": "c4", "at": "T4", "who": "resume-agent", "added": [], "changed": ["Versions"], "deleted": [], "renamed": []},
        {"commit": "c3", "at": "T3", "who": "claude", "added": [], "changed": [], "deleted": [], "renamed": [{"from": "Old notes", "to": "Notes"}]},
        {"commit": "c2", "at": "T2", "who": "user", "added": [], "changed": ["Versions"], "deleted": [], "renamed": []},
        {"commit": "c1", "at": "T1", "who": "user", "added": ["Versions", "Old notes"], "changed": [], "deleted": [], "renamed": []},
    ]
    reads = []
    import automatu.canvases as canvases
    monkeypatch.setattr(canvases, "is_added", lambda c: c == "R")
    monkeypatch.setattr(context, "read_canvas_script", lambda c: after["T4"])
    monkeypatch.setattr(context, "canvas_history", lambda c: {"history": {"on": True}, "commits": commits})
    monkeypatch.setattr(context, "read_canvas_at", lambda c, when: reads.append(when) or {"script": after[when]})
    monkeypatch.setattr(context, "_utc", lambda t: t)
    context._dated.clear()
    context._versions.clear()
    return reads


def test_the_outline_dates_each_box_by_the_write_that_last_changed_its_words(monkeypatch):
    reads = _history(monkeypatch)
    a = context.outline("R")
    got = {b.name: (b.changed_at, b.changed_by, b.exact) for b in a.boxes}
    assert got["V3"] == ("T4", "resume-agent", True), "added in the newest write"
    assert got["V2"] == ("T2", "user", True), "reworded at T2; the write at T4 changed another box of its totem"
    assert got["V1"] == ("T1", None, False), "unchanged since the history began: only that it has not changed since"
    assert got["Loose"] == ("T1", None, False), "a renamed totem keeps its boxes' dates"
    assert a.history is True and a.totems == ["Versions", "Notes"]
    assert [b.hex for b in a.boxes] == ["h:R/tm-v/V1", "h:R/tm-v/V2", "h:R/tm-v/V3", "h:R/tm-n/Loose"]
    assert all("words" not in b.model_dump() for b in a.boxes), "no words: a table of contents"
    n = len(reads)
    assert n <= 3, "only the versions just before a write that touched a box's totem are read"
    context.outline("R")
    assert len(reads) == n, "asked again before the canvas changes, nothing is read again"


def test_a_canvas_without_history_is_outlined_without_dates(monkeypatch):
    _history(monkeypatch)
    monkeypatch.setattr(context, "canvas_history", lambda c: {"history": {"on": False}, "commits": []})
    a = context.outline("R")
    assert a.history is False and all(b.changed_at is None and not b.exact for b in a.boxes)
    assert "no history" in a.note
    with pytest.raises(ValueError, match="name a canvas"):
        context.outline(" ")


def test_a_box_read_for_its_words_only_leaves_out_its_code_and_keeps_its_citations(monkeypatch):
    script = ('<Canvas name="R"><Totem id="tm-r1" name="Plan"><Area name="30. Agents"><Note name="Built">'
              '- [x] placed at a desk (t-0123456789, 5f94581)</Note></Area></Totem></Canvas>')
    import automatu.canvases as canvases
    monkeypatch.setattr(canvases, "is_added", lambda c: c == "R")
    monkeypatch.setattr(context, "read_canvas_script", lambda c: script)
    monkeypatch.setattr(context, "all_bindings", lambda: [])
    monkeypatch.setattr(context, "_related", lambda c, a: [])
    monkeypatch.setattr(context, "_stack", lambda plans, s: pytest.fail("words only never reads the code under the box"))
    b = context.box_context("30", "R", words_only=True)
    assert b.stack == [] and b.decisions == [] and b.behind is None and "words_only" in b.note
    assert "t-0123456789" in b.cites, "the ids its words name come with it"
