"""The plan boxes a design's cards cite (t-1fce88864f), by the user and by an
agent. Made-up canvases, in the test store."""
from __future__ import annotations

import asyncio

import pytest

from automatu import canvases, cites, context, planner
from automatu.models import CardCites, LibraryCard, PlacedCard
from automatu.sources.canvas import NoteXDown

PLAN = ('<Canvas name="Plan"><Totem id="tm-p" name="Build Plan" plan="Plan"><Area name="1. Map"><Note name="n">w</Note></Area><Area name="2. Page"><Note name="n">w</Note>'
        '<Area name="2.1 Bar"><Note name="n">w</Note></Area></Area></Totem><Totem id="tm-h" name="How it works"><Area name="1. Map"><Note name="n">w</Note></Area></Totem></Canvas>')
OTHER = '<Canvas name="Other"><Totem id="tm-o" name="Notes"><Area name="Loose"><Note name="n">w</Note></Area></Totem></Canvas>'
MAP, PAGE, BAR, HOW, LOOSE = "h:Plan/tm-p/1. Map", "h:Plan/tm-p/2. Page", "h:Plan/tm-p/2.1 Bar", "h:Plan/tm-h/1. Map", "h:Other/tm-o/Loose"


@pytest.fixture
def d(store, monkeypatch):
    store.db().execute("DELETE FROM plan_design; DELETE FROM plan_card")
    monkeypatch.setattr(canvases, "added", lambda: ["Other", "Plan"])
    monkeypatch.setattr(context, "all_bindings", lambda: [])
    monkeypatch.setattr(context, "read_canvas_script", {"Plan": PLAN, "Other": OTHER}.__getitem__)
    made = planner.make("My design")
    return planner.save(made["id"], made["rev"], "My design", [PlacedCard(id="c1", job="Draw", method="Map"), PlacedCard(id="c2", job="Draw", method="Page")], [])


def held(design, i):
    c = next(c for c in planner.design(design["id"])["cards"] if c["id"] == i)
    return c["boxes"], c["cited"]


def test_every_box_of_the_added_canvases_can_be_cited_those_of_a_plan_first(d):
    got = cites.citable()
    assert [b.ref for b in got] == [MAP, PAGE, BAR, LOOSE, HOW] and [b.plan for b in got] == [True] * 3 + [False] * 2
    assert got[2].totem == "Build Plan"


def test_the_user_cites_and_takes_back_and_the_open_page_is_not_stale(d):
    after = cites.cite_one(d["id"], "c1", add=MAP)
    assert held(d, "c1") == ([MAP], {}) and after["rev"] == d["rev"]
    old = [PlacedCard(**c) for c in d["cards"]]
    old[0].x = 50
    saved = planner.save(d["id"], d["rev"], "My design", old, [])
    assert (saved["cards"][0]["x"], saved["cards"][0]["boxes"]) == (50, [MAP]), "a save from before the citation keeps it"
    cites.cite_one(d["id"], "c1", remove=MAP)
    assert held(d, "c1") == ([], {})
    with pytest.raises(ValueError, match="not in the design"):
        cites.cite_one(d["id"], "c9", add=MAP)


def test_only_a_box_that_is_there_now_is_cited(d, monkeypatch):
    for bad, why in (("2. Page", "hex ref"), ("h:Plan/tm-p/9. Gone", "no such box"), ("h:Secret/tm-1/1. X", "not in AutomatU")):
        with pytest.raises(ValueError, match=why):
            cites.cite_one(d["id"], "c1", add=bad)
    assert cites.cite_one(d["id"], "c1", add="h:plan/TM-P/1. map")["cards"][0]["boxes"] == [MAP], "as the canvas writes it"

    def down(_):
        raise NoteXDown("NoteX's engine is not running")
    monkeypatch.setattr(context, "read_canvas_script", down)
    with pytest.raises(RuntimeError, match="not running"):
        cites.cite("My design", [CardCites(card="c1", boxes=[PAGE])], "haiku")
    assert held(d, "c1")[0] == [MAP]


def test_an_agent_replaces_only_its_own_citations_and_hears_what_was_refused(d):
    cites.cite_one(d["id"], "c1", add=MAP)
    r = cites.cite("my design", [CardCites(card="c1", boxes=[MAP, PAGE, "h:Plan/tm-p/9. Gone"]), CardCites(card="c9", boxes=[PAGE])], " haiku ")
    assert held(d, "c1") == ([MAP, PAGE], {PAGE: "haiku"}), "the user's own stays the user's"
    assert [(x.card, x.box) for x in r.refused] == [("c1", "h:Plan/tm-p/9. Gone"), ("c9", "")] and r.uncited == ["c2 Page"]
    cites.cite("My design", [CardCites(card="c1", boxes=[HOW])], "gemini")
    cites.cite("My design", [CardCites(card="c1", boxes=[BAR])], "haiku")
    assert held(d, "c1") == ([MAP, HOW, BAR], {HOW: "gemini", BAR: "haiku"})
    cites.cite_one(d["id"], "c1", add=BAR)
    cites.cite("My design", [CardCites(card="c1")], "haiku")
    assert held(d, "c1") == ([MAP, HOW, BAR], {HOW: "gemini"}), "one the user cites too is the user's"
    assert planner.for_agent("My design").cards[0].id == "c1" and planner.for_agent("My design").cards[0].cited == {HOW: "gemini"}
    for by, what in (("", []), ("haiku", []), ("x" * 61, [CardCites(card="c1")])):
        with pytest.raises(ValueError):
            cites.cite("My design", what, by)


def test_a_duplicate_keeps_the_citations_and_a_page_cannot_make_one_up(d):
    cites.cite("My design", [CardCites(card="c1", boxes=[MAP])], "haiku")
    now = planner.design(d["id"])
    twin = PlacedCard(**{**now["cards"][0], "id": "c3", "boxes": [MAP, "h:Plan/tm-p/Forged"]})
    c3 = planner.save(d["id"], now["rev"], "My design", [PlacedCard(**c) for c in now["cards"]] + [twin], [])["cards"][2]
    assert (c3["boxes"], c3["cited"]) == ([MAP], {MAP: "haiku"})


def test_a_library_cards_boxes_can_be_taken_back_and_return_with_a_swap(d):
    planner.add_cards([LibraryCard(project="P", job="Draw", method="Hexes", boxes=[MAP])])
    lib = planner.cards("hexes")[0]
    own, put = PlacedCard(**d["cards"][0]), PlacedCard(id="c5", card=lib.id, job="Draw", method="Hexes")
    s = planner.save(d["id"], d["rev"], "My design", [own, put], [])
    assert held(d, "c5") == ([MAP], {})
    cites.cite_one(d["id"], "c5", remove=MAP)
    s = planner.save(d["id"], s["rev"], "My design", [own, put], [])
    assert held(d, "c5")[0] == [], "the next save does not bring it back"
    planner.save(d["id"], s["rev"], "My design", [PlacedCard(id="c1", card=lib.id, job="Draw", method="Hexes"), put], [])
    assert held(d, "c1")[0] == [MAP]


def test_the_page_cites_and_no_other_page_does(d, monkeypatch):
    from fastapi.testclient import TestClient
    from automatu.serve import app
    c, own = TestClient(app), {"origin": "http://testserver"}
    body = {"id": d["id"], "card": "c1", "add": MAP}
    assert c.post("/api/planner/cite", json=body, headers={"origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/planner/cite", json=body, headers=own).json()["design"]["cards"][0]["boxes"] == [MAP]
    assert "no such box" in c.post("/api/planner/cite", json={**body, "add": "h:Plan/tm-p/X"}, headers=own).json()["problem"]
    assert c.get("/api/planner/cites", params={"id": d["id"]}).json()["cards"]["c1"] == {"boxes": [MAP], "cited": {}}
    assert len(c.get("/api/planner/boxes").json()["boxes"]) == 5

    def down(_):
        raise NoteXDown("NoteX's engine is not running")
    monkeypatch.setattr(context, "read_canvas_script", down)
    assert c.get("/api/planner/boxes").json() == {"boxes": [], "problem": "NoteX's engine is not running"}
    assert "not running" in c.post("/api/planner/cite", json=body, headers=own).json()["problem"], "said on the page, not a server error"
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    assert c.post("/api/planner/cite", json=body, headers=own).status_code == 403
    assert c.get("/api/planner/cites", params={"id": d["id"]}).status_code == 403 and c.get("/api/planner/boxes").status_code == 403


def test_an_agent_cites_through_the_one_tool_that_writes(d):
    from automatu import mcp_server
    r = asyncio.run(mcp_server.server.call_tool("cite", {"design": "My design", "cites": [{"card": "c2", "boxes": [PAGE]}], "by": "haiku"}))
    assert "2. Page" in str(r) and held(d, "c2") == ([PAGE], {PAGE: "haiku"})


def test_a_card_undo_brings_back_has_the_boxes_it_cited_and_no_page_can_make_one_up(d):
    planner.add_cards([LibraryCard(project="Asker", job="Search", method="By rules", boxes=[PAGE])])
    lib = planner.cards()[0].id
    cites.cite("My design", [CardCites(card="c1", boxes=[MAP])], "haiku")
    cites.cite_one(d["id"], "c1", add=BAR)
    d = planner.save(d["id"], d["rev"], "My design", [PlacedCard(**c) for c in d["cards"]] + [PlacedCard(id="c3", card=lib, job="Search", method="By rules")], [])
    cites.cite_one(d["id"], "c3", remove=PAGE)
    was = [PlacedCard(**c) for c in planner.design(d["id"])["cards"]]
    d = planner.save(d["id"], d["rev"], "My design", [was[1]], [])
    d = planner.save(d["id"], d["rev"], "My design", [was[1]], [])   # and something else is done before it comes back
    was[0].boxes.append(LOOSE)
    was[0].cited[LOOSE] = "haiku"
    d = planner.save(d["id"], d["rev"], "My design", was, [], back=["c1", "c3"])
    assert held(d, "c1") == ([MAP, BAR], {MAP: "haiku"}), "its own, by whom they were, and not one it never had"
    assert held(d, "c3") == ([], {}) and d["cards"][2]["was"] == "Asker > Search > By rules", "one the user had taken off stays off"
    mine = PlacedCard(id="c1", card=lib, job="Search", method="By rules")
    d = planner.save(d["id"], d["rev"], "My design", [mine, *was[1:]], [])
    assert held(d, "c1")[0] == [PAGE]
    d = planner.save(d["id"], d["rev"], "My design", was, [], back=["c1"])
    assert held(d, "c1") == ([MAP, BAR], {MAP: "haiku"}), "a swap taken back"


def test_a_duplicate_has_all_of_the_design_and_goes_its_own_way(d):
    from automatu.models import LineKind, PlanFlow, PlanLine, PlanRegion
    cites.cite("My design", [CardCites(card="c1", boxes=[MAP])], "haiku")
    cites.cite_one(d["id"], "c2", add=PAGE)
    d = planner.save(d["id"], d["rev"], "My design", [PlacedCard(**c) for c in d["cards"]], [PlanLine(a="c1", b="c2", k="k1", f={"f1": 1})],
                     [PlanRegion(id="r1", name="R", x=0, y=0, w=9, h=9)], [LineKind(id="k1", name="Words")], [PlanFlow(id="f1", name="Asks")])
    two = planner.copy(d["id"], " My design  (copy) ")
    same = ("cards", "lines", "regions", "kinds", "flows")
    assert two["name"] == "My design (copy)" and two["id"] != d["id"] and [two[k] for k in same] == [d[k] for k in same]
    assert held(two, "c1") == ([MAP], {MAP: "haiku"}) and held(two, "c2") == ([PAGE], {})
    planner.save(two["id"], two["rev"], two["name"], [PlacedCard(**two["cards"][0])], [])
    assert planner.design(d["id"])["cards"] == d["cards"]
    with pytest.raises(ValueError, match="already"):
        planner.copy(d["id"], "my design (copy)")
    planner.remove(two["id"])
    with pytest.raises(ValueError, match="no such design"):
        planner.copy(two["id"], "Third")
