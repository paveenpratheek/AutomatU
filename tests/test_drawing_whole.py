"""Agents drawing whole designs (t-279fe23933): regions, places apart, tunnels
and flows, in designs made for agents. In the test store."""
from __future__ import annotations

import asyncio

import pytest

from automatu import arranging, drawing, planner
from automatu.models import DrawCard, DrawFlow, DrawLine, DrawRegion, DrawStep, DrawTunnel, PlacedCard, PlanFlow, PlanGroup, PlanLine, PlanRegion, PlanTunnel

D = "Whole"
CARD = (arranging.W, arranging.H)


@pytest.fixture
def clean(store):
    store.db().execute("DELETE FROM plan_design; DELETE FROM plan_card")
    return store


def card(name, region=None, **over):
    return DrawCard(name=name, job="Do", region=region, **over)


def lines(*said):
    """'A > B > C: rows' as lines"""
    out = []
    for s in said:
        path, _, means = s.partition(": ")
        names = path.split(" > ")
        out += [DrawLine(source=a, target=b, means=means) for a, b in zip(names, names[1:])]
    return out


def steps(path):
    return [DrawStep(source=x.source, target=x.target) for x in lines(path)]


@pytest.fixture
def whole(clean):
    """App and, inside Code, Read and Decide in one place; Tables in another, with a tunnel between."""
    return drawing.draw(D, "Claude", True, [card("User", "App"), card("Page", "App"), card("Reader", "Read"), card("Model", "read"), card("Rules", "Decide"), card("Orders", "Tables"), card("Clock", "Tables")],
                        lines("User > Page > Reader > Model: question", "Model > Rules", "Orders > Rules: rows", "Rules > Page: answer", "Orders > Clock"),
                        regions=[DrawRegion(name="App"), DrawRegion(name="Code"), DrawRegion(name="Read", inside="Code"), DrawRegion(name="Decide", inside="Code"), DrawRegion(name="Tables", place="Data")],
                        tunnels=[DrawTunnel(name="Way", places=["", "data"])],
                        flows=[DrawFlow(name="Ask", group="Asking", steps=steps("User > Page > Reader > Model > Rules > Page"))])


def held():
    d = planner.design_called(D)
    return d, {c["method"]: c for c in d["cards"]}, {r["name"]: r for r in d["regions"]}


def by_the_user(d, **over):
    """A save from the page, with everything in it as the page sends it."""
    d = {**d, **over}
    return planner.save(d["id"], d["rev"], d["name"], [PlacedCard(**c) for c in d["cards"]], [PlanLine(**x) for x in d["lines"]], [PlanRegion(**r) for r in d["regions"]],
                        None, [PlanFlow(**f) for f in d["flows"]], None, [PlanTunnel(**t) for t in d["tunnels"]], [PlanGroup(**g) for g in d["groups"]])


def moved(x, dx, dy):
    return {**x, "x": x["x"] + dx, "y": x["y"] + dy}


def overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def within(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]


def check_the_drawing(want: dict[str, str], around: dict[str, str]):
    """Every card wholly in the region it was given, every region in the one round it, and nothing on anything else."""
    d, c, r = held()
    cards = {n: (x["x"], x["y"], *CARD) for n, x in c.items()}
    areas = {n: (x["x"], x["y"], x["w"], x["h"]) for n, x in r.items()}
    ends = [(e["x"], e["y"], arranging.END, arranging.end_tall(sum(x.get("t") == t["id"] for x in d["lines"]))) for t in d["tunnels"] for e in t["ends"]]
    assert {n: planner.region_of(x, d["regions"]).split(" > ")[-1] for n, x in c.items()} == want
    assert all(within(cards[n], areas[a]) for n, a in want.items() if a) and all(within(areas[a], areas[b]) for a, b in around.items())
    solid = [*cards.values(), *ends]
    assert not [(a, b) for i, a in enumerate(solid) for b in solid[:i] if overlap(a, b)]
    out = lambda n: [n, *(out(around[n]) if n in around else [])]
    names = list(areas)
    assert not [(a, b) for i, a in enumerate(names) for b in names[:i] if overlap(areas[a], areas[b]) and a not in out(b) and b not in out(a)]
    return d, c, r


WHERE = {"User": "App", "Page": "App", "Reader": "Read", "Model": "Read", "Rules": "Decide", "Orders": "Tables", "Clock": "Tables"}
AROUND = {"Read": "Code", "Decide": "Code"}


def test_a_whole_design_in_one_call(whole):
    assert (whole.refused, whole.cards, whole.regions, whole.tunnels, whole.flows, whole.not_joined, whole.in_no_region, whole.flow_gaps) == ([], 7, 5, 1, 1, [], [], [])
    d, c, r = check_the_drawing(WHERE, AROUND)
    assert {x["by"] for x in (*d["regions"], *d["tunnels"], *d["flows"], *d["groups"])} == {"Claude"}
    assert c["User"]["x"] < c["Page"]["x"] < c["Reader"]["x"] < c["Model"]["x"] < c["Rules"]["x"], "the loop back to the page is told from where the agent began"
    assert r["Tables"]["y"] - max(r[n]["y"] + r[n]["h"] for n in ("App", "Code")) > 520, "the other place is far enough to be one"
    assert [d["flows"][0]["g"], d["groups"][0]["name"]] == [d["groups"][0]["id"], "Asking"]
    a = planner.for_agent(D)
    assert a.flows[0].group == "Asking" and [s.split(":")[0] for s in a.flows[0].steps][0::4] == ["Do > User to Do > Page", "Do > Rules to Do > Page"] and a.tunnels == ["Way: 1 lines, between the main place and Data"] and a.regions[-1] == "Tables, in the place Data"


def test_a_line_between_two_places_goes_through_their_tunnel_by_itself(whole):
    d, c, _ = held()
    through = [x for x in d["lines"] if x.get("t")]
    assert [(x["a"], x["b"], x["e"]) for x in through] == [(c["Orders"]["id"], c["Rules"]["id"], 1)], "it goes in at the end in its first card's place"
    r = drawing.draw(D, "Claude", cards=[card("Log", "Far")], regions=[DrawRegion(name="Far", place="Logs")], lines=lines("Rules > Log", "Rules > Orders"))
    assert [(x.what, "no tunnel" in x.why, "'" not in x.why.split("apart,")[-1].split(", and")[0]) for x in r.refused] == [("Rules to Log", True, True)] and r.not_joined == [f"{held()[1]['Log']['id']} Log"]
    drawing.draw(D, "Claude", tunnels=[DrawTunnel(name="Second", places=["", "Data"])])
    r = drawing.draw(D, "Claude", lines=[*lines("Rules > Clock"), DrawLine(source="User", target="Clock", through="second"), DrawLine(source="User", target="Model", through="Way")])
    assert ["say in through" in r.refused[0].why, "one place" in r.refused[1].why, len(r.refused)] == [True, True, 2]
    d, c, _ = held()
    assert next(x for x in d["lines"] if x["b"] == c["Clock"]["id"] and x["a"] == c["User"]["id"])["t"] == next(t["id"] for t in d["tunnels"] if t["name"] == "Second")
    check_the_drawing({**WHERE, "Log": "Far"}, AROUND)


def test_a_region_that_grows_pushes_nothing_onto_anything(whole):
    more = [f"M{n}" for n in range(6)]
    drawing.draw(D, "Antigravity", cards=[card(n, "Read") for n in more], lines=lines("Reader > " + " > ".join(more)))
    drawing.draw(D, "Antigravity", cards=[card("Loose")], regions=[DrawRegion(name="Empty")])
    r = held()[2]
    assert r["Empty"]["w"] >= CARD[0] and r["Empty"]["h"] >= CARD[1]
    check_the_drawing({**WHERE, **dict.fromkeys(more, "Read"), "Loose": ""}, AROUND)
    assert drawing.draw(D, "Claude", lines=lines("Loose > User")).in_no_region == [f"{held()[1]['Loose']['id']} Loose"]


def test_the_same_call_again_changes_nothing(whole):
    before = held()[0]
    r = drawing.draw(D, "Claude", regions=[DrawRegion(name="read", inside="code"), DrawRegion(name="Tables", place="DATA")], tunnels=[DrawTunnel(name="way", places=["Data", ""])], lines=lines("User > Page: question"),
                     flows=[DrawFlow(name="ask", group="asking", steps=steps("User > Page > Reader > Model > Rules > Page"))])
    assert r.refused == [] and held()[0] == before


def test_a_card_or_region_goes_elsewhere_with_its_lines(whole):
    ids = {n: c["id"] for n, c in held()[1].items()}
    r = drawing.draw(D, "Claude", cards=[DrawCard(id=ids["Rules"], region="Tables")])
    assert r.refused == []
    d, c, _ = check_the_drawing({**WHERE, "Rules": "Tables"}, AROUND)
    ways = {(x["a"], x["b"]): x.get("t", "") for x in d["lines"]}
    assert [bool(ways[ids[a], ids[b]]) for a, b in (("Orders", "Rules"), ("Model", "Rules"), ("Rules", "Page"))] == [False, True, True]
    drawing.draw(D, "Claude", regions=[DrawRegion(name="Decide", inside="", place="Third")])
    assert "no way" in drawing.draw(D, "Claude", cards=[DrawCard(id=ids["Model"], region="Decide")]).refused[0].why
    assert planner.region_of(held()[1]["Model"], held()[0]["regions"]) == "Code > Read", "it stays as it was"
    r = drawing.draw(D, "Claude", regions=[DrawRegion(name="Read", inside="")])
    assert r.refused == [] and planner.region_of(held()[1]["Reader"], held()[0]["regions"]) == "Read"


def test_what_cannot_be_is_refused_and_said(whole):
    def why(**kw):
        r = drawing.draw(D, kw.pop("by", "Claude"), **kw)
        return [x.why for x in r.refused]
    assert "inside itself" in why(regions=[DrawRegion(name="Code", inside="Read")])[0]
    assert "no region called" in why(cards=[card("X", "Nowhere")])[0] and "X" not in held()[1]
    assert "leave place out" in why(regions=[DrawRegion(name="Read", inside="Code", place="Data")])[0]
    assert "nothing is drawn" in why(tunnels=[DrawTunnel(name="T", places=["", "Moon"])])[0] and "two places" in why(tunnels=[DrawTunnel(name="T", places=["Data", "data"])])[0]
    assert "Claude drew a region" in why(by="Antigravity", regions=[DrawRegion(name="Read", inside="App")])[0], "a name used twice by accident moves no one's region"
    assert "Claude drew a flow" in why(by="Antigravity", flows=[DrawFlow(name="Ask", steps=steps("User > Page"))])[0] and "Claude drew a tunnel" in why(by="Antigravity", remove_tunnels=["Way"])[0]
    assert "two regions" in why(regions=[DrawRegion(name="New"), DrawRegion(name="new", inside="App")])[0]
    assert "go" in why(remove_tunnels=["Way"])[0] and "stays between" in (why(regions=[DrawRegion(name="Third", place="Third")]) or why(tunnels=[DrawTunnel(name="Way", places=["", "Third"])]))[0]
    f = lambda **kw: why(flows=[DrawFlow(name="F", **kw)])[0]
    assert "steps" in f() and "step 2: no line goes from Page to User" in f(steps=steps("User > Page > User")) and "already" in f(steps=steps("User > Page") * 2) and "no card called" in f(steps=steps("User > Nobody"))
    assert [x["name"] for x in held()[0]["flows"]] == ["Ask"]


def test_a_flow_that_jumps_is_drawn_and_said(whole):
    r = drawing.draw(D, "Claude", flows=[DrawFlow(name="Jump", steps=[*steps("User > Page"), *steps("Orders > Rules > Page")])])
    assert r.refused == [] and r.flow_gaps == ["Jump, step 2: it starts at Orders, which no step before it reaches"]
    r = drawing.draw(D, "Claude", flows=[DrawFlow(name="Jump", steps=steps("Orders > Rules > Page"))])
    assert r.flow_gaps == [] and len(planner.for_agent(D).flows[1].steps) == 2 and planner.for_agent(D).flows[1].group == ""


def test_what_an_agent_made_goes_with_the_last_that_needed_it(whole):
    drawing.draw(D, "Claude", remove_flows=["ask"])
    assert held()[0]["flows"] == held()[0]["groups"] == [] and not any(x.get("f") for x in held()[0]["lines"])
    drawing.draw(D, "Claude", remove_regions=["Read"])
    assert planner.region_of(held()[1]["Reader"], held()[0]["regions"]) == "Code", "what it held stays, in the region round it"
    way = [x for x in held()[0]["lines"] if x.get("t")]
    assert drawing.draw(D, "Claude", remove_regions=["Tables"]).refused == [] and [x for x in held()[0]["lines"] if x.get("t")] == way
    assert held()[1]["Orders"]["y"] - held()[2]["Code"]["y"] > arranging.FAR - 100, "its cards stay in the other place, beside the tunnel"
    r = drawing.draw(D, "Claude", remove_lines=lines("Orders > Rules"), remove_tunnels=["Way"])
    assert r.refused == [] and r.removed == ["Orders to Rules", "tunnel Way"] and held()[0]["tunnels"] == []


def test_what_the_user_moved_or_changed_is_the_users(whole):
    d, c, r = held()
    inner = {n for n, a in WHERE.items() if a in ("Read", "Decide")}
    d = by_the_user(d, regions=[moved(x, 500, -700) if x["name"] in ("Code", "Read", "Decide") else x for x in d["regions"]], cards=[moved(x, 500, -700) if x["method"] in inner else x for x in d["cards"]],
                    flows=[{**d["flows"][0], "name": "Asked"}], groups=[{**d["groups"][0], "name": "Mine"}])
    assert {x["name"]: x.get("held", False) for x in d["regions"]} == {"App": False, "Code": True, "Read": False, "Decide": False, "Tables": False} and not any(x["held"] for x in d["cards"]), "what went along with it was not moved by itself"
    assert d["flows"][0]["edited"] == d["groups"][0]["edited"] == "user" and d["flows"][0]["by"] == "Claude"
    r = drawing.draw(D, "Claude", regions=[DrawRegion(name="Code", inside="App")], cards=[card("New", "Read")], lines=lines("Model > New"), flows=[DrawFlow(name="Asked", steps=steps("User > Page"))], remove_regions=["Code"], remove_flows=["asked"])
    assert len(r.refused) == 4 and all("the user" in x.why and "ask them" in x.why for x in r.refused)
    now, c2, r2 = check_the_drawing({**WHERE, "New": "Read"}, AROUND)
    code = next(x for x in d["regions"] if x["name"] == "Code")
    assert (r2["Code"]["x"], r2["Code"]["y"]) == (code["x"], code["y"]) and r2["Code"]["w"] > code["w"], "it stays where the user put it, and grew for the new card"


def test_a_card_the_user_moved_in_a_region_stays_and_so_does_the_region(whole):
    d, c, r = held()
    d = by_the_user(d, cards=[moved(x, 0, 20) if x["method"] == "Reader" else x for x in d["cards"]])
    assert [x["method"] for x in d["cards"] if x["held"]] == ["Reader"]
    drawing.draw(D, "Claude", cards=[DrawCard(id=c["Model"]["id"], tools="Haiku"), card("New", "Decide")], lines=lines("Rules > New"))
    c2 = check_the_drawing({**WHERE, "New": "Decide"}, AROUND)[1]
    assert (c2["Reader"]["x"], c2["Reader"]["y"]) == (c["Reader"]["x"], c["Reader"]["y"] + 20)
    assert "the user put this card" in drawing.draw(D, "Claude", cards=[DrawCard(id=c["Reader"]["id"], region="App")]).refused[0].why
    assert "the user put something in it" in drawing.draw(D, "Claude", regions=[DrawRegion(name="Read", inside="App")]).refused[0].why
    assert "the user put something in it" in drawing.draw(D, "Claude", regions=[DrawRegion(name="Code", inside="App")]).refused[0].why, "at any depth"


def test_a_tunnel_the_user_moved_stays_and_one_who_only_saves_changes_nothing(whole):
    d = held()[0]
    same = by_the_user(d)
    assert [same[k] for k in ("regions", "tunnels", "flows", "groups", "cards")] == [d[k] for k in ("regions", "tunnels", "flows", "groups", "cards")]
    ends = [{"x": 5000, "y": -900}, d["tunnels"][0]["ends"][1]]
    d = by_the_user(same, tunnels=[{**d["tunnels"][0], "ends": ends}])
    drawing.draw(D, "Claude", cards=[card("New", "App")], lines=lines("New > User", "Orders > New"))
    assert held()[0]["tunnels"][0]["ends"][0] == ends[0] and "moved" in drawing.draw(D, "Claude", remove_tunnels=["Way"]).refused[0].why


def test_a_region_the_user_drew_is_the_users_and_takes_no_agents_card(whole):
    d, c, r = held()
    code = r["Code"]
    mine = {"id": "r1", "name": "Mine", "x": code["x"] - 40, "y": code["y"] - 60, "w": code["w"] + 80, "h": code["h"] + 100}
    d = by_the_user(d, regions=[*d["regions"], mine])
    assert "the user made the region" in drawing.draw(D, "Claude", cards=[card("X", "Mine")]).refused[0].why
    drawing.draw(D, "Claude", cards=[card(f"M{n}", "Read") for n in range(5)], lines=lines("Model > M0 > M1 > M2 > M3 > M4"))
    now, c, r = held()
    assert (r["Mine"]["x"], r["Mine"]["y"]) == (mine["x"], mine["y"]) and planner.region_of(c["M4"], now["regions"]) == "Mine > Code > Read", "it reaches round what it held"
    assert "only the user" in drawing.draw(D, "Claude", remove_regions=["Mine"]).refused[0].why


def test_a_page_from_before_keeps_who_drew_what(whole):
    d = held()[0]
    strip = lambda all_: [{k: v for k, v in x.items() if k not in ("by", "at", "place")} for x in all_]
    after = by_the_user(d, regions=strip(d["regions"]), tunnels=strip(d["tunnels"]), flows=strip(d["flows"]), groups=strip(d["groups"]))
    assert [after[k] for k in ("regions", "tunnels", "flows", "groups")] == [d[k] for k in ("regions", "tunnels", "flows", "groups")]


def test_a_circle_is_laid_out_from_the_card_drawn_first(clean):
    drawing.draw(D, "Claude", True, [card("User", "App"), card("Page", "App"), card("Server", "App"), card("Start", "App")],
                 lines("User > Page > Server: question", "Server > Page > User: answer", "Start > Server"), regions=[DrawRegion(name="App")])
    c = held()[1]
    assert c["User"]["x"] < c["Page"]["x"] < c["Server"]["x"]


def test_kinds_past_the_colours_are_told_apart_by_their_dash(clean):
    names = [f"N{n}" for n in range(12)]
    drawing.draw(D, "Claude", True, [card(n) for n in names], [DrawLine(source=a, target=b, means=f"kind {a}") for a, b in zip(names, names[1:])])
    looks = [(k["color"], k["dash"]) for k in held()[0]["kinds"]]
    assert len(set(looks)) == 11 and {h for _, h in looks[:8]} == {"solid"} and {h for _, h in looks[8:]} == {"dash"}


def test_an_agent_draws_a_whole_design_through_the_mcp_server(whole):
    from automatu.mcp_server import server

    async def go():
        return await server.call_tool("draw", {"design": D, "by": "Antigravity", "regions": [{"name": "Tests", "place": "Tests"}], "tunnels": [{"name": "To tests", "places": ["", "Tests"]}], "cards": [{"name": "Test", "job": "Checks", "region": "Tests"}],
                                               "lines": [{"source": "Rules", "target": "Test", "means": "answer"}], "flows": [{"name": "Checked", "group": "Asking", "steps": [{"source": "Rules", "target": "Test"}]}]})
    got = asyncio.run(go()).structured_content
    assert (got["refused"], got["regions"], got["tunnels"], got["flows"], got["in_no_region"]) == ([], 6, 2, 2, [])
    check_the_drawing({**WHERE, "Test": "Tests"}, AROUND)
