"""Agents drawing in the Build Planner (t-b863bda6fc): cards and lines, only in
designs made for agents. In the test store."""
from __future__ import annotations

import asyncio
import threading

import pytest

from automatu import arranging, drawing, planner
from automatu.models import DrawCard, DrawLine, PlacedCard, PlanLine, PlanRegion


@pytest.fixture
def clean(store):
    store.db().execute("DELETE FROM plan_design; DELETE FROM plan_card")
    return store


def card(name, job="Do", **over):
    return DrawCard(name=name, job=job, **over)


def line(a, b, means=""):
    return DrawLine(source=a, target=b, means=means)


@pytest.fixture
def three(clean):
    """Ask > Rules > Answer, drawn by Antigravity."""
    return drawing.draw("SQL", "Antigravity", True, [card("Ask"), card("Rules", takes=["question"]), card("Answer")], [line("Ask", "Rules", "question"), line("rules", "ANSWER")])


def held(name="SQL"):
    d = planner.design_called(name)
    return d, {c["method"]: c for c in d["cards"]}


def by_the_user(d, cards=None, lines=None, **over):
    """A save from the page."""
    return planner.save(d["id"], d["rev"], d["name"], [PlacedCard(**c) for c in (cards or d["cards"])], [PlanLine(**x) for x in (d["lines"] if lines is None else lines)], **over)


def test_an_agent_makes_a_design_and_draws_cards_and_lines_in_one_call(three):
    assert (three.made, [(c.id, c.name) for c in three.drawn], three.cards, three.lines, three.refused, three.not_joined) == (True, [("a1", "Ask"), ("a2", "Rules"), ("a3", "Answer")], 3, 2, [], [])
    d, c = held()
    assert d["agents"] and {x["by"] for x in c.values()} == {"Antigravity"} and [x["by"] for x in d["lines"]] == ["Antigravity"] * 2
    assert [(k["name"], k["by"]) for k in d["kinds"]] == [("question", "Antigravity")] and d["lines"][0]["k"] == d["kinds"][0]["id"]
    assert [x["agents"] for x in planner.designs()] == [True]
    a = planner.for_agent("sql")
    assert a.agents and (a.cards[0].drawn_by, a.cards[0].came_from) == ("Antigravity", "drawn by Antigravity") and "change it with draw" in a.how_to_use and "change nothing" not in a.how_to_use


def test_the_users_own_designs_are_never_drawn_in(clean, three):
    d = planner.make("Mine")
    mine = by_the_user(d, [PlacedCard(id="c1", job="Do", method="Hand").model_dump()])
    for kw in (dict(cards=[card("X")]), dict(remove_cards=["Hand"]), dict(cards=[DrawCard(id="c1", name="Y")])):
        with pytest.raises(ValueError, match="user's own design"):
            drawing.draw("mine", "Claude", **kw)
    with pytest.raises(ValueError, match="already"):
        drawing.draw("Mine", "Claude", True, [card("X")])
    assert planner.design(d["id"]) == mine and "change nothing" in planner.for_agent("Mine").how_to_use
    twin = planner.copy(held()[0]["id"], "SQL (copy)")
    assert not twin["agents"] and {c["by"] for c in twin["cards"]} == {"Antigravity"}, "a duplicate is the user's, and still says who drew"
    with pytest.raises(ValueError, match="user's own design"):
        drawing.draw("SQL (copy)", "Claude", cards=[card("X")])


def test_a_mistyped_name_makes_no_design(three):
    with pytest.raises(ValueError, match="no design called"):
        drawing.draw("SQLL", "Claude", cards=[card("X")])
    assert [d["name"] for d in planner.designs()] == ["SQL"]


def test_who_drew_a_card_stays_and_who_changed_it_is_said(three):
    r = drawing.draw("SQL", "Claude", cards=[DrawCard(id="a2", tools="Python", gives=["SQL"])])
    c = held()[1]["Rules"]
    assert [x.id for x in r.drawn] == ["a2"] and (c["by"], c["edited"], c["tools"], c["gives"], c["takes"]) == ("Antigravity", "Claude", "Python", ["SQL"], ["question"]), "what was left out stays"
    drawing.draw("SQL", "Antigravity", cards=[DrawCard(id="a2", tools="SQL")])
    assert held()[1]["Rules"]["edited"] == ""
    drawing.draw("SQL", "Claude", cards=[card("Check")], lines=[line("Check", "Answer")])
    assert [held()[1][m]["by"] for m in ("Rules", "Check")] == ["Antigravity", "Claude"]


def test_the_rest_is_drawn_when_a_part_is_refused_and_a_call_sent_again_makes_no_twins(three):
    r = drawing.draw("SQL", "Claude", cards=[card("Ask"), DrawCard(id="c9", name="Z"), DrawCard(name="No job"), card("a > b"), card("Log", kind="data store")],
                     lines=[line("Answer", "Log"), line("Log", "Nowhere"), line("Log", "log")], remove_cards=["Gone"], remove_lines=[line("Ask", "Answer")])
    assert [x.what for x in r.refused] == ["Ask to Answer", "Gone", "Ask", "c9", "No job", "a > b", "Log to Nowhere", "Log to log"]
    assert "as a1" in r.refused[2].why and [c.name for c in r.drawn] == ["Log"] and held()[1]["Log"]["shape"] == "store"
    rev = held()[0]["rev"]
    again = drawing.draw("SQL", "Claude", cards=[card("log")], lines=[line("Answer", "Log")])
    assert again.cards == 4 and again.lines == 3 and held()[0]["rev"] == rev, "nothing changed, so an open page reads nothing again"


def test_two_cards_of_one_name_are_told_apart(three):
    drawing.draw("SQL", "Claude", cards=[card("Rules", "Check")])
    r = drawing.draw("SQL", "Claude", lines=[line("Rules", "Answer"), line("Check > Rules", "Answer"), line("a1", "a4")])
    assert [(x.what, "a2, a4" in x.why) for x in r.refused] == [("Rules to Answer", True)] and r.lines == 4


def test_removing_takes_a_cards_lines_and_a_meaning_no_line_has_any_more(three):
    r = drawing.draw("SQL", "Claude", remove_cards=["Ask"], remove_lines=[line("Rules", "Answer")])
    d, c = held()
    assert (r.removed, sorted(c), d["lines"], d["kinds"]) == (["Rules to Answer", "a1 Ask"], ["Answer", "Rules"], [], []) and r.not_joined == ["a2 Rules", "a3 Answer"]


def test_what_the_user_put_changed_or_joined_is_the_users(three):
    d, c = held()
    c["Rules"]["works_on"] = "tables"
    mine = PlacedCard(id="c1", job="Do", method="Mine", by="Claude").model_dump()
    d = by_the_user(d, [*d["cards"], mine], [*d["lines"], {"a": "a3", "b": "c1"}])
    c = held()[1]
    assert (c["Rules"]["edited"], c["Mine"]["by"], c["Mine"]["held"], c["Ask"]["edited"], c["Ask"]["held"]) == ("user", "", True, "", False), "the page cannot say an agent drew a card"
    r = drawing.draw("SQL", "Antigravity", cards=[DrawCard(id="a2", tools="X"), DrawCard(id="c1", tools="X")], remove_cards=["Rules", "Mine", "Answer"],
                     remove_lines=[line("Answer", "Mine")], lines=[line("Answer", "Mine", "rows"), line("Rules", "Mine")])
    assert len(r.refused) == 7 and all("user" in x.why for x in r.refused) and r.lines == 4, "a line to it can still be drawn"
    assert not held()[0]["kinds"][1:], "a refused line leaves no meaning behind"


def test_the_users_own_design_marks_nothing(clean):
    d = by_the_user(planner.make("Mine"), [PlacedCard(id="c1", job="Do", method="Hand").model_dump()])
    d["cards"][0].update(method="Foot", x=50)
    c = by_the_user(d)["cards"][0]
    assert (c["by"], c["edited"], c["held"]) == ("", "", False)


def test_a_card_undo_brings_back_is_still_the_agents(three):
    d, c = held()
    gone = by_the_user(d, [c["Rules"], c["Answer"]], [])
    assert held()[1].keys() == {"Rules", "Answer"}
    by_the_user(gone, [c["Ask"], c["Rules"], c["Answer"]], d["lines"], back=["a1"])
    assert held()[1]["Ask"]["by"] == "Antigravity" and [x["by"] for x in held()[0]["lines"]] == ["Antigravity"] * 2


def test_an_agent_says_its_name(three):
    for by in ("", "user", " User ", "x" * 61):
        with pytest.raises(ValueError, match="your own name"):
            drawing.draw("SQL", by, cards=[card("X")])
    with pytest.raises(ValueError, match="nothing to draw"):
        drawing.draw("SQL", "Claude")


# ------------------------------------------------------------- where the cards go

def apart(cards):
    """No two cards touch."""
    return all(abs(a["x"] - b["x"]) >= arranging.W or abs(a["y"] - b["y"]) >= arranging.H for i, a in enumerate(cards) for b in cards[:i])


def test_cards_stand_left_to_right_along_the_lines_and_never_on_each_other(three):
    c = held()[1]
    assert c["Ask"]["x"] < c["Rules"]["x"] < c["Answer"]["x"] and len({x["y"] for x in c.values()}) == 1, "a chain is one straight row"
    drawing.draw("SQL", "Claude", cards=[card(n) for n in ("Words", "Check", "Alone", "Alone too")],
                 lines=[line("Words", "Answer"), line("Rules", "Check"), line("Check", "Answer"), line("Answer", "Rules")])
    d, c = held()
    assert apart(d["cards"]) and c["Rules"]["x"] < c["Check"]["x"] < c["Answer"]["x"], "the line back from Answer makes no other order"
    assert c["Words"]["x"] == c["Check"]["x"], "what only gives stands next to what takes from it"
    assert min(c["Alone"]["y"], c["Alone too"]["y"]) > max(x["y"] for n, x in c.items() if "Alone" not in n)


def test_a_card_the_user_moved_and_one_in_a_region_stay(three):
    d, c = held()
    c["Rules"].update(x=2000, y=900)
    by_the_user(d, regions=[PlanRegion(id="r1", name="App", x=c["Ask"]["x"] - 20, y=c["Ask"]["y"] - 40, w=300, h=200)])
    ask = (c["Ask"]["x"], c["Ask"]["y"])
    drawing.draw("SQL", "Claude", cards=[card("First"), card("Second")], lines=[line("First", "Ask"), line("Second", "Ask"), line("Second", "Rules")])
    d, c = held()
    assert (c["Rules"]["x"], c["Rules"]["y"], c["Rules"]["held"], c["Rules"]["edited"]) == (2000, 900, True, "") and (c["Ask"]["x"], c["Ask"]["y"]) == ask
    assert apart(d["cards"]) and [planner.region_of(x, d["regions"]) for x in d["cards"]] == ["App", "", "", "", ""], "no new card lands in the user's region"


def test_new_cards_go_along_when_the_user_moved_the_whole_drawing(three):
    d, c = held()
    for x in c.values():
        x["x"] += 5000
    by_the_user(d)
    drawing.draw("SQL", "Claude", cards=[card("Log")], lines=[line("Answer", "Log")])
    c = held()[1]
    assert c["Log"]["x"] == c["Answer"]["x"] + arranging.W + arranging.GAP_X and c["Log"]["y"] == c["Answer"]["y"]


def test_a_long_chain_goes_on_in_the_next_row_so_it_can_be_read(clean):
    names = [f"Step {n}" for n in range(1, 10)]
    drawing.draw("Long", "Claude", True, [card(n) for n in names], [line(a, b) for a, b in zip(names, names[1:])])
    d, c = held("Long")
    assert apart(d["cards"]) and len({x["y"] for x in c.values()}) == 3 and max(x["x"] for x in c.values()) < 1000
    order = sorted(c.values(), key=lambda x: (x["y"], x["x"]))
    assert [x["method"] for x in order] == names, "read as text is, left to right and down"


# ------------------------------------------------------------- at once

def test_two_agents_drawing_at_once_both_get_through(three):
    from automatu.store import close
    wrong, go = [], threading.Barrier(2)

    def agent(name):
        try:
            go.wait()
            for n in range(8):
                r = drawing.draw("SQL", name, cards=[card(f"{name} {n}")], lines=[line(f"{name} {n}", "Rules")])
                wrong.extend(r.refused)
        except Exception as e:
            wrong.append(e)
        finally:
            close()
    both = [threading.Thread(target=agent, args=(n,)) for n in ("Claude", "Antigravity")]
    [t.start() for t in both], [t.join(60) for t in both]
    d, c = held()
    assert not wrong and len(d["cards"]) == 19 and len(d["lines"]) == 18 and len({x["id"] for x in d["cards"]}) == 19 and apart(d["cards"])
    assert sorted(x["by"] for x in c.values()) == ["Antigravity"] * 11 + ["Claude"] * 8


def test_a_save_from_before_a_drawing_is_refused_so_the_page_can_put_them_together(three):
    d = held()[0]
    drawing.draw("SQL", "Claude", cards=[card("X")])
    with pytest.raises(planner.Stale):
        by_the_user(d)
    assert "X" in held()[1]


# ------------------------------------------------------------- how it is reached

def test_the_page_hears_of_a_drawing_and_of_a_new_design(three):
    from fastapi.testclient import TestClient
    from automatu.serve import app
    c, d = TestClient(app), held()[0]
    was = c.get(f"/api/planner/cites?id={d['id']}").json()
    drawing.draw("SQL", "Claude", cards=[card("X")])
    drawing.draw("Other", "Claude", True)
    now = c.get(f"/api/planner/cites?id={d['id']}").json()
    assert was["rev"] == d["rev"] < now["rev"] and "a4" in now["cards"] and [x["name"] for x in now["designs"]] == ["Other", "SQL"]
    assert len(c.get("/api/planner/cites").json()["designs"]) == 2, "with no design open too"
    assert c.get("/api/planner/cites?id=999999").status_code == 404


def test_an_agent_draws_through_the_mcp_server(three):
    from automatu.mcp_server import server
    r = asyncio.run(server.call_tool("draw", {"design": "SQL", "by": "Claude", "cards": [{"name": "X", "job": "Do"}], "lines": [{"source": "Answer", "target": "X"}]}))
    assert "X" in held()[1] and not getattr(r, "is_error", False)
    with pytest.raises(Exception, match="(?i)extra|forbid|not permitted"):
        asyncio.run(server.call_tool("draw", {"design": "SQL", "by": "Claude", "cards": [{"name": "Y", "job": "Do", "x": 5}]}))
    assert "Y" not in held()[1], "where a card goes is not the agent's to say"
