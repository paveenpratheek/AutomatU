"""The Build Planner (box 45, t-4350e5719a): cards made from built projects, and
designs holding copies of them. Made-up cards, in the test store."""
from __future__ import annotations

import asyncio
import json

import pytest

from automatu import planner
from automatu.models import LibraryCard, PlacedCard, PlanLine, Protocol

SEARCH = dict(project="Finder", job="Search", method="Hybrid", tools="BM25 + vectors", works_on="documents", takes=["question", "index"],
              gives=["passages"], finds=["semantic search"], boxes=["h:Finder/tm-1/3. Search"])
RULES = dict(project="Asker", job="Search", method="By rules", works_on="database tables", takes=["question"], gives=["rows"],
             finds=["structured data retrieval"], boxes=["h:Asker/tm-2/6. Resolve"])
ANSWER = dict(project="Finder", job="Answer", method="Cited", takes=["Passages"], gives=["answer"])


@pytest.fixture
def lib(store):
    store.db().execute("DELETE FROM plan_design; DELETE FROM plan_card")
    planner.add_cards([LibraryCard(**c) for c in (SEARCH, RULES, ANSWER)])
    return {c.method: c for c in planner.cards()}


def placed(i, c, **over):
    return PlacedCard(**{"id": i, "card": c.id, **c.model_dump(include={"project", "job", "method", "tools", "works_on", "takes", "gives"}), **over})


def test_a_card_is_named_by_its_path_and_found_by_what_it_is_for(lib):
    assert planner.path_of(lib["Hybrid"]) == "Finder > Search > Hybrid > BM25 + vectors"
    assert planner.path_of(lib["By rules"]) == "Asker > Search > By rules", "what is not said is left out"
    assert [c.method for c in planner.cards("structured data")] == ["By rules"]
    assert [c.method for c in planner.cards("search")] == ["By rules", "Hybrid"], "every card of a job, by project"
    assert planner.cards("structured vectors") == []


def test_cards_are_added_all_or_none_and_the_same_path_is_brought_up_to_date(lib):
    assert planner.add_cards([LibraryCard(**{**SEARCH, "gives": ["hits"]})]) == {"added": 0, "updated": 1}
    assert planner.cards("hybrid")[0].gives == ["hits"]
    for bad in ({**ANSWER, "job": " "}, {**ANSWER, "method": "a > b"}, {**ANSWER, "boxes": ["3. Search"]}):
        with pytest.raises(ValueError):
            planner.add_cards([LibraryCard(**{**ANSWER, "project": "New"}), LibraryCard(**bad)])
    assert planner.cards("new") == []


def test_changing_an_imported_card_never_changes_the_original(lib):
    d = planner.make("My RAG")
    d = planner.save(d["id"], d["rev"], "My RAG", [placed("c1", lib["Hybrid"], method="Vectors only", tools="", gives=["hits"])], [])
    c = d["cards"][0]
    assert (c["method"], c["was"]) == ("Vectors only", "Finder > Search > Hybrid > BM25 + vectors")
    assert c["boxes"] == ["h:Finder/tm-1/3. Search"]
    assert planner.cards("hybrid")[0] == lib["Hybrid"], "the library card is as it was"
    planner.add_cards([LibraryCard(**{**SEARCH, "boxes": ["h:Finder/tm-1/9. Later"]})])
    again = planner.save(d["id"], d["rev"], "My RAG", [PlacedCard(**c)], [])["cards"][0]
    assert again["boxes"] == ["h:Finder/tm-1/3. Search"], "nor does a later change of the original reach the copy"


def test_where_a_card_came_from_is_the_librarys_word_not_the_pages(lib):
    d = planner.make("D")
    forged = placed("c1", lib["Hybrid"]).model_copy(update={"project": "Mine", "was": "Mine > all", "boxes": ["h:X/tm-9/Z"]})
    own = PlacedCard(id="c2", job="Rerank", method="To find", project="Finder", was="Finder > Rerank", boxes=["h:X/tm-9/Z"])
    c1, c2 = planner.save(d["id"], d["rev"], "D", [forged, own], [])["cards"]
    assert (c1["project"], c1["was"]) == ("Finder", "Finder > Search > Hybrid > BM25 + vectors")
    assert (c2["project"], c2["was"], c2["boxes"]) == ("", "", []), "the user's own card comes from no project"
    swapped = placed("c1", lib["By rules"])
    got = planner.save(d["id"], d["rev"] + 1, "D", [swapped], [])["cards"][0]
    assert (got["project"], got["boxes"]) == ("Asker", ["h:Asker/tm-2/6. Resolve"]), "a swap takes the other card's origin"


def test_a_save_made_on_an_older_copy_is_refused_and_loses_nothing(lib):
    d = planner.make("D")
    planner.save(d["id"], d["rev"], "D", [placed("c1", lib["Cited"])], [])
    with pytest.raises(planner.Stale):
        planner.save(d["id"], d["rev"], "D", [], [])
    assert len(planner.design(d["id"])["cards"]) == 1


def test_lines_join_cards_of_the_design_once(lib):
    d = planner.make("D")
    two = [placed("a", lib["Hybrid"]), placed("b", lib["Cited"])]
    d = planner.save(d["id"], d["rev"], "D", two, [PlanLine(a="a", b="b"), PlanLine(a="a", b="b"), PlanLine(a="a", b="a")])
    assert d["lines"] == [{"a": "a", "b": "b"}]
    with pytest.raises(ValueError, match="joins two cards"):
        planner.save(d["id"], d["rev"], "D", two, [PlanLine(a="a", b="gone")])


MCP = {"id": "p1", "kind": "MCP", "type": "http", "bearer": True, "token": "ASKER_TOKEN", "tools": ["ask", " read "]}


def test_a_card_carries_its_protocols_into_a_design_and_a_line_leaves_by_one(lib):
    planner.add_cards([LibraryCard(project="Desks", job="System", method="Desks", protocols=[MCP, {"kind": "A2A", "tools": ["resume"]}])])
    c = planner.cards("a2a resume")[0]
    assert planner.path_of(c) == "System > Desks", "a whole project is named once"
    assert [(p.id, p.kind, p.tools) for p in c.protocols] == [("p1", "MCP", ["ask", "read"]), ("p2", "A2A", ["resume"])]
    d = planner.make("D")
    two = [placed("a", c, protocols=c.protocols), placed("b", lib["Cited"])]
    lines = [PlanLine(a="a", b="b", p="p1"), PlanLine(a="a", b="b", p="p1"), PlanLine(a="a", b="b", p="p2"), PlanLine(a="a", b="b")]
    d = planner.save(d["id"], d["rev"], "D", two, lines)
    assert d["lines"] == [{"a": "a", "b": "b", "p": "p1"}, {"a": "a", "b": "b", "p": "p2"}, {"a": "a", "b": "b"}]
    r = planner.for_agent("D")
    assert r.cards[0].protocols == ["MCP, Streamable HTTP, bearer token kept in ASKER_TOKEN, tools: ask, read", "A2A, skills: resume"]
    assert [(ln.through, ln.matches) for ln in r.lines] == [("MCP", None), ("A2A", None), ("", None)]
    with pytest.raises(ValueError, match="does not carry"):
        planner.save(d["id"], d["rev"], "D", two, [PlanLine(a="b", b="a", p="p1")])
    two[0] = two[0].model_copy(update={"protocols": []})
    assert planner.save(d["id"], d["rev"], "D", two, [])["cards"][0]["protocols"] == []
    assert len(planner.cards("a2a resume")[0].protocols) == 2, "the library card keeps its own"


def test_a_design_holds_where_a_token_is_kept_and_never_the_token(lib):
    d = planner.make("D")
    made_up = "ab12" * 8
    for bad in (made_up, "Bearer " + made_up, "AU-" + "2345-6789"):
        with pytest.raises(ValueError, match="never the token itself") as e:
            planner.save(d["id"], d["rev"], "D", [placed("a", lib["Cited"], protocols=[{**MCP, "token": bad}])], [])
        assert bad not in str(e.value)
    for good in ("AUTOMATU_WORKDESKS_TOKEN_2", "work-desks/secrets/tokens.json, automatu", "AU-XXXX-XXXX", "the user's password manager"):
        d = planner.save(d["id"], d["rev"], "D", [placed("a", lib["Cited"], protocols=[{**MCP, "token": good}])], [])
        assert d["cards"][0]["protocols"][0]["token"] == good
    d = planner.save(d["id"], d["rev"], "D", [placed("a", lib["Cited"], protocols=[{**MCP, "type": "stdio"}, {"id": "p2", "kind": "A2A", "type": "sse"}])], [])
    p1, p2 = d["cards"][0]["protocols"]
    assert (p1["bearer"], p1["token"], p2["type"]) == (False, "", ""), "stdio takes no token, and only an MCP has a type"


def test_designs_are_named_once_and_a_removed_one_frees_its_name(lib):
    d = planner.make(" My   RAG ")
    assert d["name"] == "My RAG"
    with pytest.raises(ValueError, match="already"):
        planner.make("my rag")
    other = planner.make("Other")
    with pytest.raises(ValueError, match="already"):
        planner.save(other["id"], other["rev"], "MY RAG", [], [])
    assert planner.design(other["id"])["rev"] == other["rev"]
    planner.remove(d["id"])
    with pytest.raises(ValueError, match="removed"):
        planner.design(d["id"])
    assert [x["name"] for x in planner.designs()] == ["Other"]
    planner.make("My RAG")


def test_an_agent_reads_a_design_with_what_changed_and_what_does_not_match(lib):
    d = planner.make("My RAG")
    cards = [placed("a", lib["Hybrid"], tools="vectors"), placed("b", lib["Cited"]), placed("c", lib["By rules"]),
             PlacedCard(id="e", job="Show", method="A page")]
    planner.save(d["id"], d["rev"], "My RAG", cards, [PlanLine(a="a", b="b"), PlanLine(a="c", b="b"), PlanLine(a="b", b="e")])
    r = planner.for_agent("my rag")
    assert [(c.path, c.changed, c.joined) for c in r.cards] == [
        ("Finder > Search > Hybrid > vectors", True, True), ("Finder > Answer > Cited", False, True),
        ("Asker > Search > By rules", False, True), ("Show > A page", False, True)]
    assert [ln.matches for ln in r.lines] == [True, False, None], "case does not matter; a card that does not say is not judged"
    assert r.lines[1].why == "gives rows; takes Passages"
    assert planner.for_agent().designs == ["My RAG"] and not planner.for_agent().cards
    with pytest.raises(ValueError, match="there are: My RAG"):
        planner.for_agent("Nope")


def test_the_page_changes_designs_and_no_other_page_does(lib, monkeypatch):
    from fastapi.testclient import TestClient
    from automatu.serve import app
    c, own = TestClient(app), {"origin": "http://testserver"}
    assert [x["path"] for x in c.get("/api/planner").json()["cards"]][0] == "Finder > Answer > Cited"
    for path, body in (("make", {"name": "D"}), ("save", {"id": 1, "rev": 1, "name": "D"}), ("remove", {"id": 1}), ("copy", {"id": 1, "name": "E"})):
        assert c.post("/api/planner/" + path, json=body, headers={"origin": "http://evil.example"}).status_code == 403
        assert c.post("/api/planner/" + path, json=body).status_code == 403
    d = c.post("/api/planner/make", json={"name": "D"}, headers=own).json()["design"]
    body = {"id": d["id"], "rev": d["rev"], "name": "D", "cards": [{"id": "a", "card": lib["Cited"].id, "job": "Answer", "method": "Cited"}], "lines": []}
    assert c.post("/api/planner/save", json=body, headers=own).json()["design"]["rev"] == d["rev"] + 1
    assert c.post("/api/planner/save", json=body, headers=own).json()["stale"] is True
    assert c.post("/api/planner/make", json={"name": "d"}, headers=own).json()["problem"]
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    assert c.get("/api/planner").status_code == 403, "never in the public showcase"
    assert c.get("/api/planner/design", params={"id": d["id"]}).status_code == 403
    assert c.post("/api/planner/remove", json={"id": d["id"]}, headers=own).status_code == 403


def test_the_command_adds_cards_from_a_file_and_lists_them_as_one(lib, tmp_path, capsys):
    from automatu.cli import main
    f = tmp_path / "cards.json"
    f.write_text(json.dumps([{**ANSWER, "project": "Third"}]), encoding="utf-8")
    assert main(["cards", "add", str(f)]) == 0 and "1 added" in capsys.readouterr().out
    assert main(["cards", "list"]) == 0
    f.write_text(capsys.readouterr().out, encoding="utf-8")
    assert main(["cards", "add", str(f)]) == 0 and "0 added, 4 brought up to date" in capsys.readouterr().out
    f.write_text('[{"job": "x"}]', encoding="utf-8")
    assert main(["cards", "add", str(f)]) == 1


def test_the_agents_tools_answer_from_the_same_store(lib):
    from automatu import mcp_server
    r = asyncio.run(mcp_server.server.call_tool("cards", {"query": "structured"}))
    assert "Asker" in str(r)


def test_an_mcp_has_a_role_and_a_line_ends_at_it(lib):
    def card(i, name, role, **over):
        return PlacedCard(id=i, job="System", method=name, protocols=[{"id": "p1", "kind": "MCP", "role": role, "type": "stdio", **over}])
    cards = [card("a", "Agent", "client"), card("b", "AutomatU", "host"), card("c", "Desk", "server"), card("d", "Older", ""),
             PlacedCard(id="e", job="System", method="Resume", protocols=[{"id": "p1", "kind": "A2A", "role": "host"}])]
    wires = [PlanLine(a="a", b="b", p="p1", q="p1"), PlanLine(a="a", b="b", p="p1", q="p1"), PlanLine(a="b", b="c", p="p1", q="p1"), PlanLine(a="b", b="a", p="p1", q="p1"),
             PlanLine(a="c", b="b", p="p1"), PlanLine(a="b", b="e", p="p1", q="p1"), PlanLine(a="d", b="b", p="p1", q="p1"), PlanLine(a="b", b="d", p="p1")]
    d = planner.make("Roles")
    d = planner.save(d["id"], d["rev"], "Roles", cards, wires)
    assert d["lines"][0] == {"a": "a", "b": "b", "p": "p1", "q": "p1"} and len(d["lines"]) == 7, "kept once"
    assert d["cards"][4]["protocols"][0]["role"] == "", "only an MCP has a role"
    r = planner.for_agent("Roles")
    assert [(ln.through, ln.into, ln.matches) for ln in r.lines] == [
        ("MCP client", "MCP host", None), ("MCP host", "MCP server", None), ("MCP host", "MCP client", False), ("MCP server", "", False),
        ("MCP host", "A2A", False), ("MCP", "MCP host", None), ("MCP host", "", None)]
    assert "only calls" in r.lines[2].why and "only answers" in r.lines[3].why and "do not speak" in r.lines[4].why
    assert r.cards[0].protocols == ["MCP, client: it only calls, stdio"] and "a host to what it reaches" in r.cards[1].protocols[0]
    with pytest.raises(ValueError, match="ends at a protocol"):
        planner.save(d["id"], d["rev"], "Roles", cards, [PlanLine(a="a", b="b", q="p2")])


def test_a_design_keeps_its_regions_and_an_agent_reads_which_card_is_in_which(lib):
    from pydantic import ValidationError

    from automatu.models import PlanRegion
    cards = [PlacedCard(id="a", job="System", method="Map", x=20, y=20), PlacedCard(id="b", job="System", method="Page", x=320, y=20),
             PlacedCard(id="c", job="System", method="GitX", x=900, y=20)]
    regions = [PlanRegion(id="r2", name="  Pages ", x=300, y=5, w=280, h=150), PlanRegion(id="r1", name="AutomatU", x=0, y=0, w=600, h=200)]
    d = planner.make("Regions")
    assert d["regions"] == []
    d = planner.save(d["id"], d["rev"], "Regions", cards, [PlanLine(a="c", b="a")], regions)
    assert [r["name"] for r in d["regions"]] == ["Pages", "AutomatU"]
    r = planner.for_agent("Regions")
    assert [c.region for c in r.cards] == ["AutomatU", "AutomatU > Pages", ""] and r.regions == ["Pages", "AutomatU"]
    d = planner.save(d["id"], d["rev"], "Regions", cards, [])
    assert len(d["regions"]) == 2, "a page that knows of no regions leaves them"
    for bad in ([regions[0], regions[0]], [PlanRegion(id=f"r{i}", name="x", x=0, y=0, w=1, h=1) for i in range(61)]):
        with pytest.raises(ValueError):
            planner.save(d["id"], d["rev"], "Regions", cards, [], bad)
    for over in ({"w": 0}, {"x": float("nan")}, {"h": 1e9}):
        with pytest.raises(ValidationError):
            PlanRegion(**{"id": "r", "name": "x", "x": 0, "y": 0, "w": 1, "h": 1, **over})
    assert planner.save(d["id"], d["rev"], "Regions", cards, [], [])["regions"] == []


def test_a_card_keeps_its_shape_and_an_agent_reads_what_it_is(lib):
    from pydantic import ValidationError
    d = planner.make("Shapes")
    d = planner.save(d["id"], d["rev"], "Shapes", [PlacedCard(id="a", job="System", method="Cache", shape="store"), PlacedCard(id="b", job="System", method="Place")], [])
    assert [c["shape"] for c in d["cards"]] == ["store", ""]
    assert [c.kind for c in planner.for_agent("Shapes").cards] == ["data store", "step"]
    with pytest.raises(ValidationError):
        PlacedCard(id="a", job="System", method="Cache", shape="star")


def test_a_line_is_of_a_kind_the_user_made_and_an_agent_reads_what_it_means(lib):
    from pydantic import ValidationError

    from automatu.models import LineKind
    cards = [PlacedCard(id=i, job="System", method=m) for i, m in (("a", "Map"), ("b", "Page"), ("c", "GitX"))]
    kinds = [LineKind(id="k1", name="  Plan   words ", color="green", dash="dash"), LineKind(id="k2", name="Vectors", color="violet", dash="dot")]
    d = planner.make("Kinds")
    assert d["kinds"] == []
    lines = [PlanLine(a="a", b="b", k="k1"), PlanLine(a="b", b="c")]
    d = planner.save(d["id"], d["rev"], "Kinds", cards, lines, [], kinds)
    assert d["kinds"][0] == {"id": "k1", "name": "Plan words", "color": "green", "dash": "dash"}
    assert d["lines"] == [{"a": "a", "b": "b", "k": "k1"}, {"a": "b", "b": "c"}]
    r = planner.for_agent("Kinds")
    assert r.kinds == ["Plan words (green, dashed)", "Vectors (violet, dotted)"] and [x.means for x in r.lines] == ["Plan words", ""]
    d = planner.save(d["id"], d["rev"], "Kinds", cards, [PlanLine(a="a", b="b"), PlanLine(a="a", b="c")])
    assert len(d["kinds"]) == 2 and d["lines"] == [{"a": "a", "b": "b", "k": "k1"}, {"a": "a", "b": "c"}], "a page that knows of no kinds leaves them"
    for bad_kinds, bad_lines in (([kinds[0], kinds[0]], []), ([LineKind(id="", name="x")], []), ([], [PlanLine(a="a", b="b", k="k1")]),
                                 ([LineKind(id=f"k{i}", name="x") for i in range(25)], [])):
        with pytest.raises(ValueError):
            planner.save(d["id"], d["rev"], "Kinds", cards, bad_lines, [], bad_kinds)
    for over in ({"color": "#123456"}, {"dash": "wavy"}):
        with pytest.raises(ValidationError):
            LineKind(**{"id": "k", "name": "x", **over})


def test_an_acp_is_a_client_that_starts_an_agent(lib):
    def acp(which, tools, **over):
        return [Protocol(**{"id": "p1", "kind": "ACP", "role": which, "type": "stdio", "tools": tools, **over})]
    cards = [PlacedCard(id="a", job="Host", method="AutomatU", protocols=acp("client", ["claude", "agy"])),
             PlacedCard(id="b", job="Agent", method="Claude", protocols=acp("agent", ["claude-agent-acp"])),
             PlacedCard(id="c", job="Context", method="GitX", protocols=[Protocol(id="p1", kind="MCP", role="server")])]
    lines = [PlanLine(a=a, b=b, p="p1", q="p1") for a, b in (("a", "b"), ("b", "a"), ("a", "c"))]
    d = planner.make("Acp")
    d = planner.save(d["id"], d["rev"], "Acp", cards, lines)
    r = planner.for_agent("Acp")
    assert r.cards[0].protocols == ["ACP, client: it starts an agent and sends it prompts, stdio, starts: claude, agy"]
    assert r.cards[1].protocols == ["ACP, agent: a client starts it, and it answers, stdio, runs as: claude-agent-acp"]
    assert [(x.through, x.into) for x in r.lines[:1]] == [("ACP client", "ACP agent")] and r.lines[0].matches is None and not r.lines[0].why
    assert "leaves an ACP agent" in r.lines[1].why and r.lines[2].why == "ACP and MCP do not speak to each other"
    for over, kept in ((dict(role="host"), ("", "stdio")), (dict(type="sse"), ("agent", "")), (dict(kind="A2A"), ("", ""))):   # what that protocol does not have
        d = planner.save(d["id"], d["rev"], "Acp", [PlacedCard(id="b", job="Agent", method="Claude", protocols=acp("agent", [], **over))], [])
        assert (d["cards"][0]["protocols"][0]["role"], d["cards"][0]["protocols"][0]["type"]) == kept


def test_a_design_keeps_its_flows_and_an_agent_reads_them_step_by_step(lib):
    from automatu.models import LineKind, PlanFlow
    cards = [PlacedCard(id=i, job="System", method=m) for i, m in (("a", "Map"), ("b", "Page"), ("c", "GitX"))]
    flows, kinds = [PlanFlow(id="f1", name="  A commit  comes in "), PlanFlow(id="f2", name="Empty")], [LineKind(id="k1", name="Code")]
    lines = [PlanLine(a="a", b="b", f={"f1": 5}), PlanLine(a="c", b="a", k="k1", f={"f1": 2}), PlanLine(a="b", b="c")]
    d = planner.make("Flows")
    assert d["flows"] == []
    d = planner.save(d["id"], d["rev"], "Flows", cards, lines, [], kinds, flows)
    assert d["flows"] == [{"id": "f1", "name": "A commit comes in"}, {"id": "f2", "name": "Empty"}]
    assert [x.get("f") for x in d["lines"]] == [{"f1": 5}, {"f1": 2}, None]
    r = planner.for_agent("Flows")
    assert [(f.name, f.steps) for f in r.flows] == [("A commit comes in", ["System > GitX to System > Map: Code", "System > Map to System > Page"]), ("Empty", [])]
    d = planner.save(d["id"], d["rev"], "Flows", cards, [PlanLine(a="a", b="b"), PlanLine(a="b", b="a")])
    assert len(d["flows"]) == 2 and [x.get("f") for x in d["lines"]] == [{"f1": 5}, None], "a page that knows of no flows leaves them"
    for bad_flows, f in (([flows[0], flows[0]], {}), ([PlanFlow(id="", name="x")], {}), ([], {"f1": 1}), (flows, {"f1": 0}), ([PlanFlow(id=f"f{i}", name="x") for i in range(25)], {})):
        with pytest.raises(ValueError):
            planner.save(d["id"], d["rev"], "Flows", cards, [PlanLine(a="a", b="b", f=f)], [], kinds, bad_flows)


def test_flows_are_kept_in_groups_and_a_group_can_be_empty(lib):
    from automatu.models import PlanFlow, PlanGroup
    cards = [PlacedCard(id=i, job="System", method=m) for i, m in (("a", "Map"), ("b", "Page"))]
    groups = [PlanGroup(id="g1", name=" GitX "), PlanGroup(id="g2", name="CanvasX Studio")]
    flows = [PlanFlow(id="f1", name="A commit", g="g1"), PlanFlow(id="f2", name="Loose")]
    d = planner.make("Groups")
    assert d["groups"] == []
    d = planner.save(d["id"], d["rev"], "Groups", cards, [PlanLine(a="a", b="b", f={"f1": 1})], [], [], flows, groups=groups)
    assert d["groups"] == [{"id": "g1", "name": "GitX"}, {"id": "g2", "name": "CanvasX Studio"}], "the second has no flow yet"
    assert d["flows"] == [{"id": "f1", "name": "A commit", "g": "g1"}, {"id": "f2", "name": "Loose"}]
    assert [(f.name, f.group) for f in planner.for_agent("Groups").flows] == [("A commit", "GitX"), ("Loose", "")]
    d = planner.save(d["id"], d["rev"], "Groups", cards, [PlanLine(a="a", b="b", f={"f1": 1})], [], [], flows)
    assert len(d["groups"]) == 2 and d["flows"][0]["g"] == "g1", "a page that sends no groups leaves them"
    d = planner.save(d["id"], d["rev"], "Groups", cards, [PlanLine(a="a", b="b", f={"f1": 1})], [], [], None, groups=groups[1:])
    assert d["flows"][0] == {"id": "f1", "name": "A commit"}, "a removed group leaves its flows in none"
    assert planner.copy(d["id"], "Groups again")["groups"] == [{"id": "g2", "name": "CanvasX Studio"}]
    for bad_flows, bad_groups in (([PlanFlow(id="f1", name="x", g="g9")], groups), ([], [groups[0], groups[0]]), ([], [PlanGroup(id="", name="x")]), ([], [PlanGroup(id=f"g{i}", name="x") for i in range(25)])):
        with pytest.raises(ValueError):
            planner.save(d["id"], d["rev"], "Groups", cards, [], [], [], bad_flows, groups=bad_groups)


def test_a_line_goes_through_a_tunnel_and_an_agent_reads_what_it_joins(lib):
    from pydantic import ValidationError

    from automatu.models import PlanFlow, PlanTunnel
    cards = [PlacedCard(id=i, job="System", method=m) for i, m in (("a", "Agent"), ("b", "Record"))]
    gitx = PlanTunnel(id="t1", name=" GitX ", ends=[{"x": 0, "y": 0}, {"x": 5000, "y": 0}])
    lines = [PlanLine(a="a", b="b", t="t1", f={"f1": 1}), PlanLine(a="b", b="", t="t1", e=1, n=1), PlanLine(a="b", t="t1", e=1, n=2), PlanLine(a="b", t="t1", e=1, n=2), PlanLine(a="a", b="b")]
    d = planner.make("Dug")
    assert d["tunnels"] == []
    d = planner.save(d["id"], d["rev"], "Dug", cards, lines, [], [], [PlanFlow(id="f1", name="Asks")], None, [gitx])
    assert d["tunnels"] == [{"id": "t1", "name": "GitX", "ends": [{"x": 0, "y": 0}, {"x": 5000, "y": 0}]}]
    assert d["lines"] == [{"a": "a", "b": "b", "f": {"f1": 1}, "t": "t1", "e": 0}, {"a": "b", "b": "", "t": "t1", "e": 1, "n": 1}, {"a": "b", "b": "", "t": "t1", "e": 1, "n": 2}, {"a": "a", "b": "b"}]
    r = planner.for_agent("Dug")
    assert r.tunnels == ["GitX: 3 lines, 2 of them loose"] and r.flows[0].steps == ["System > Agent to System > Record: by the tunnel GitX"]
    assert (r.lines[0].target, r.lines[0].tunnel, r.lines[1].target) == ("System > Record", "GitX", "") and "loose" in r.lines[1].why
    assert planner.copy(d["id"], "Dug 2")["tunnels"] == d["tunnels"]
    assert len(planner.save(d["id"], d["rev"], "Dug", cards, [PlanLine(a="a", b="b", t="t1")])["tunnels"]) == 1, "a page that knows of no tunnels leaves them"
    d = planner.design(d["id"])
    for bad_lines, tunnels in (([PlanLine(a="a", b="")], [gitx]), ([PlanLine(a="a", b="b", t="t9")], [gitx]), ([PlanLine(a="a", b="b", t="t1")], []), ([PlanLine(a="a", b="zz", t="t1")], [gitx]), ([], [gitx, gitx])):
        with pytest.raises(ValueError):
            planner.save(d["id"], d["rev"], "Dug", cards, bad_lines, [], [], [], None, tunnels)
    with pytest.raises(ValidationError):
        PlanTunnel(id="t", name="x", ends=[{"x": 0, "y": 0}])
