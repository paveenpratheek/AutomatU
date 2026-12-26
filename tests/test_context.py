"""What an agent can ask (t-5fece0836c): boxes and repositories found by the
names an agent would use, and every tool of the MCP server but cite and draw only reads."""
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
    assert sorted(t.name for t in tools) == ["agents", "box", "canvases", "cards", "cite", "design", "draw", "find", "notices", "outline", "shelf", "since"]
    for t in tools:
        assert t.annotations.read_only_hint == (t.name not in ("cite", "draw")) and t.annotations.destructive_hint == (t.name == "draw"), t.name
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
    import automatu.notices       # noqa: F401 - loaded with the stand-in, it would keep it for every later test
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


# ------------------------------------------------------------- find says how far a box is built (t-f71f55efdc)

def test_a_checklist_is_counted_wherever_a_dash_brings_its_mark():
    from automatu.sources.canvas import checklist_of
    assert checklist_of("Built: - [ ] settings\n- [x] the guard (1e3275d)\n- [X] tried") == (2, 3), "a note's name runs onto its first line"
    assert checklist_of("a [x] with no dash is no checklist line") == (0, 0)
    assert checklist_of("") == (0, 0)


def test_a_box_is_built_partly_built_planned_or_a_record():
    assert context.box_state("- [x] a\n- [x] b", True) == ("built", 2, 2)
    assert context.box_state("- [x] a\n- [ ] b", True) == ("partly built", 1, 2)
    assert context.box_state("Built: - [ ] a\n- [ ] b", True) == ("planned", 0, 2)
    assert context.box_state("How it works: words only", True) == ("in a plan, no checklist", 0, 0)
    assert context.box_state("How it works: words only", False) == ("record", 0, 0)


def _find_canvas(monkeypatch, closeness):
    """A canvas of four boxes, each as close to the question as closeness says."""
    import numpy as np
    script = ('<Canvas name="C"><Totem name="Plan" plan="X">'
              '<Area name="40. Settings"><Note name="Built">- [ ] the settings\n- [ ] the guard reads them</Note></Area>'
              '<Area name="30. Agents"><Note name="Built">- [x] the chat (5f94581)\n- [ ] tried with Claude</Note></Area>'
              '<Area name="31. Reads"><Note name="Built">- [x] reads run without a card (1e3275d)</Note></Area>'
              '</Totem><Totem name="How it works"><Area name="The guard"><Note name="How">every call is judged</Note></Area></Totem></Canvas>')
    monkeypatch.setattr(context, "_canvases", lambda: ["C"])
    monkeypatch.setattr(context, "read_canvas_script", lambda c: script)
    monkeypatch.setattr(context, "all_bindings", lambda: [])
    monkeypatch.setattr("automatu.embed.embed_texts", lambda texts: [np.array([1.0, 0.0])])
    monkeypatch.setattr("automatu.embed.normalise", lambda v: v)
    vec = lambda c: np.array([c, (1 - c * c) ** 0.5])
    monkeypatch.setattr("automatu.profile.section_vectors",
                        lambda canvas: ({s.address: vec(closeness[s.name]) for s in canvas.sections}, 0))


def test_find_says_how_far_each_box_is_built_and_leans_to_what_exists(monkeypatch):
    # The benchmark's Q4: a planned box (40) was the closest match and was answered from as if built.
    _find_canvas(monkeypatch, {"40. Settings": 0.66, "The guard": 0.63, "30. Agents": 0.57, "31. Reads": 0.50})
    a = context.find_boxes("may a command run without asking")
    by = {b.name: b for b in a.boxes}
    assert [b.name for b in a.boxes] == ["The guard", "40. Settings", "30. Agents", "31. Reads"], \
        "a record of how it works, close behind, comes before a plan; a plan far ahead keeps its place"
    assert (by["40. Settings"].state, by["40. Settings"].done, by["40. Settings"].total) == ("planned", 0, 2)
    assert by["40. Settings"].words.startswith("[planned: 0 of 2 done] 40. Settings")
    assert by["30. Agents"].state == "partly built" and by["30. Agents"].built_by == ["5f94581"]
    assert by["31. Reads"].state == "built" and by["31. Reads"].built_by == ["1e3275d"]
    assert by["The guard"].state == "record" and by["The guard"].words.startswith("[record] The guard")
    assert by["40. Settings"].score == 0.66, "the score stays the closeness in meaning; only the order leans"


def test_find_says_what_is_still_left_on_a_box_not_fully_built(monkeypatch):
    # Drift test part 2: "6 of 8 done" and not which 2 left every take-over answer partial (t-48f903aaad).
    _find_canvas(monkeypatch, {"40. Settings": 0.66, "The guard": 0.63, "30. Agents": 0.57, "31. Reads": 0.50})
    by = {b.name: b for b in context.find_boxes("agents").boxes}
    assert by["30. Agents"].left == ["tried with Claude"]
    assert by["40. Settings"].left == ["the settings", "the guard reads them"]
    assert by["31. Reads"].left == [] and by["The guard"].left == [], "a built box or a record has nothing left"


def test_unticked_lines_are_read_wherever_a_dash_brings_them():
    from automatu.sources.canvas import unticked_of
    assert unticked_of("Built: - [ ] settings\n- [x] the guard (1e3275d)\n- [ ] tried - with Claude") == ["settings", "tried - with Claude"]
    assert unticked_of("- [ ] one - [ ] two on one line") == ["one", "two on one line"]
    assert unticked_of("") == []


def test_find_keeps_only_the_state_asked_for(monkeypatch):
    _find_canvas(monkeypatch, {"40. Settings": 0.66, "The guard": 0.63, "30. Agents": 0.57, "31. Reads": 0.50})
    assert [b.name for b in context.find_boxes("reads", state="built").boxes] == ["31. Reads"]
    with pytest.raises(ValueError, match="state is one of"):
        context.find_boxes("reads", state="done")


def test_find_and_box_say_notex_is_down_instead_of_finding_nothing(monkeypatch, tmp_path):
    # Drift rerun: with NoteX off, find answered "boxes: []" for every question (t-868586c01b).
    from automatu.sources import canvas as cv
    monkeypatch.setenv("NOTEX_RUNTIME", str(tmp_path / "no-runtime.json"))
    with pytest.raises(cv.NoteXDown, match="NoteX's engine is not running"):
        cv.read_canvas_script("C")
    _find_canvas(monkeypatch, {"40. Settings": 0.66, "The guard": 0.63, "30. Agents": 0.57, "31. Reads": 0.50})
    monkeypatch.setattr(context, "read_canvas_script", lambda c: (_ for _ in ()).throw(cv.NoteXDown(cv.NOTEX_DOWN)))
    with pytest.raises(cv.NoteXDown, match="not running"):
        context.find_boxes("agents")
    with pytest.raises(cv.NoteXDown, match="not running"):
        context.box_context("30")


def test_find_still_skips_one_canvas_notex_cannot_read(monkeypatch):
    _find_canvas(monkeypatch, {"40. Settings": 0.66, "The guard": 0.63, "30. Agents": 0.57, "31. Reads": 0.50})
    read = context.read_canvas_script
    monkeypatch.setattr(context, "_canvases", lambda: ["Gone", "C"])
    monkeypatch.setattr(context, "read_canvas_script",
                        lambda c: (_ for _ in ()).throw(RuntimeError("no canvas called Gone")) if c == "Gone" else read(c))
    assert len(context.find_boxes("agents").boxes) == 4


def test_a_box_with_no_checklist_in_a_bound_plan_says_so(monkeypatch):
    _find_canvas(monkeypatch, {"40. Settings": 0.1, "The guard": 0.9, "30. Agents": 0.1, "31. Reads": 0.1})
    monkeypatch.setattr(context, "all_bindings", lambda: [{"canvas": "C", "repo": "r", "totem": "How it works", "plan": None}])
    assert context.find_boxes("guard", k=1).boxes[0].state == "in a plan, no checklist"
