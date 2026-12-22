"""Chat groups, seen and steered (box 41): AutomatU's routes over Work Desks'
group module, on a Work Desks database made for the test and dropped after.
Made-up builders; nothing reaches the user's groups."""
from __future__ import annotations

import importlib.util
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(importlib.util.find_spec("workdesks") is None,
                                reason="Work Desks is not installed beside AutomatU")
PAGE = {"origin": "http://testserver"}
ADMIN = "postgresql://automatu:automatu@127.0.0.1:5433/postgres"


@pytest.fixture
def c(monkeypatch):
    from workdesks import store

    from automatu import localdb
    localdb.wake(ADMIN)
    name = "workdesks_au_" + uuid.uuid4().hex[:8]
    url = f"postgresql://automatu:automatu@127.0.0.1:5433/{name}"
    if store.database_state(url) == "not running":
        pytest.skip("Postgres is not running")
    store.ensure_database(url)
    monkeypatch.setenv("WORKDESKS_DB_URL", url)
    from automatu.serve import app
    try:
        yield TestClient(app)
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_the_user_makes_a_group_posts_as_user_and_closes_a_motive_from_the_page(c):
    assert c.get("/api/groups").json() == {"up": True, "note": "", "groups": []}
    j = c.post("/api/groups/make", json={"name": "build", "members": ["claude-t", "agy-t"], "codes": {"claude-t": "synth-au-1111"}},
               headers=PAGE).json()
    assert j["problem"] == "" and [m["name"] for m in j["groups"][0]["members"]] == ["agy-t", "claude-t"]
    assert {m["name"]: m["has_code"] for m in j["groups"][0]["members"]} == {"agy-t": False, "claude-t": True}
    assert "synth-au-1111" not in str(j)
    j = c.post("/api/groups/code", json={"group": "build", "name": "agy-t", "code": "synth-au-2222"}, headers=PAGE).json()
    assert j["problem"] == "" and {m["name"]: m["has_code"] for m in j["groups"][0]["members"]} == {"agy-t": True, "claude-t": True}
    assert "synth-au-2222" not in str(j)
    dup_code = c.post("/api/groups/code", json={"group": "build", "name": "agy-t", "code": "synth-au-1111"}, headers=PAGE).json()
    assert "another builder already has that code" in dup_code["problem"] and dup_code["done"] is None
    j = c.post("/api/groups/post", json={"group": "build", "text": "Which port?", "kind": "Raise", "to": ["claude-t"]},
               headers=PAGE).json()
    assert j["done"]["line"] == "M-1 #Raise @claude-t: Which port?" and j["done"]["author"] == "User"
    leak = c.post("/api/groups/post", json={"group": "build", "text": "Do not leak synth-au-1111!", "motive": "M-1"},
                  headers=PAGE).json()
    assert "may not contain a builder's secret code" in leak["problem"] and leak["done"] is None
    j = c.post("/api/groups/post", json={"group": "build", "text": "And this", "kind": "Raise", "to": ["claude-t"]},
               headers=PAGE).json()
    assert j["done"]["motive"] == "M-2", "the user may hold as many open motives as they like"
    bad = c.post("/api/groups/post", json={"group": "build", "text": "x", "kind": "Raise", "to": ["stranger"]}, headers=PAGE).json()
    assert "@stranger is not in the group build" in bad["problem"] and bad["done"] is None
    j = c.post("/api/groups/close", json={"group": "build", "motive": "M-1", "conclusion": "Port 7798."}, headers=PAGE).json()
    ms = j["groups"][0]["motives"]
    assert [(m["motive"], m["open"]) for m in ms] == [("M-2", True), ("M-1", False)] and ms[1]["conclusion"] == "Port 7798."
    j = c.post("/api/groups/add", json={"group": "build", "members": ["third-t"], "codes": {"third-t": "synth-au-3333"}}, headers=PAGE).json()
    assert "third-t" in [m["name"] for m in j["groups"][0]["members"]]
    assert {m["name"]: m["has_code"] for m in j["groups"][0]["members"]}["third-t"] is True
    bad_rm = c.post("/api/groups/remove", json={"group": "build", "name": "User"}, headers=PAGE).json()
    assert "User is in every group" in bad_rm["problem"] and bad_rm["done"] is None
    j = c.post("/api/groups/remove", json={"group": "build", "name": "third-t"}, headers=PAGE).json()
    assert j["problem"] == "" and [m["name"] for m in j["groups"][0]["members"]] == ["agy-t", "claude-t"]


def test_only_automatus_own_page_changes_a_group(c):
    for path, body in [("make", {"name": "g", "members": ["a"]}), ("add", {"group": "g", "members": ["b"]}),
                       ("code", {"name": "a", "code": "synth-own-1111"}),
                       ("remove", {"group": "g", "name": "a"}),
                       ("post", {"group": "g", "text": "x", "kind": "Discuss", "to": ["a"]}),
                       ("close", {"group": "g", "motive": "M-1", "conclusion": "x"})]:
        assert c.post("/api/groups/" + path, json=body, headers={"origin": "http://evil.example"}).status_code == 403
        assert c.post("/api/groups/" + path, json=body).status_code == 403, "no page named: refused too"


def test_a_builders_message_shows_in_the_users_window(c):
    from workdesks.config import db_url
    from workdesks.groups import Groups
    c.post("/api/groups/make", json={"name": "build", "members": ["claude-t"]}, headers=PAGE)
    g = Groups(db_url())
    g.join("build", "claude-t", "conv-1")
    g.post("build", "claude-t", "Can you close this?", kind="Raise", to=["User"])
    grp = c.get("/api/groups").json()["groups"][0]
    assert grp["members"][0]["conversation_id"] == "conv-1"
    assert grp["motives"][0]["lines"][0]["line"] == "M-1 #Raise @User: Can you close this?"


def test_cloud_groups_url_switch_forwards_with_bearer_and_keeps_cloud_showcase_isolated(monkeypatch):
    import json
    import httpx
    from automatu import groups as gmod
    from automatu.serve import app

    seen = []
    state = {"groups": []}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers.get("authorization")))
        if req.headers.get("authorization") != "Bearer tok-cloud-owner":
            return httpx.Response(401, json={"error": "a caller's bearer token is needed"})
        if req.method == "GET" and req.url.path == "/groups":
            return httpx.Response(200, json={"up": True, "note": "", "groups": state["groups"]})
        body = json.loads(req.content.decode("utf-8"))
        if req.url.path == "/groups/make":
            if body["name"] == "dup":
                return httpx.Response(400, json={"error": "there is already a group called dup"})
            codes = body.get("codes") or {}
            g = {"group": body["name"],
                 "members": [{"name": m, "conversation_id": None, "has_code": bool(codes.get(m))} for m in body["members"]],
                 "motives": []}
            state["groups"] = [g]
            return httpx.Response(200, json=g)
        if req.url.path == "/groups/add":
            codes = body.get("codes") or {}
            state["groups"][0]["members"].append({"name": body["members"][0], "conversation_id": None,
                                                  "has_code": bool(codes.get(body["members"][0]))})
            return httpx.Response(200, json=state["groups"][0])
        if req.url.path == "/groups/code":
            for m in state["groups"][0]["members"]:
                if m["name"] == body["name"]:
                    m["has_code"] = True
            return httpx.Response(200, json=state["groups"][0])
        if req.url.path == "/groups/remove":
            state["groups"][0]["members"] = [m for m in state["groups"][0]["members"] if m["name"] != body["name"]]
            return httpx.Response(200, json=state["groups"][0])
        if req.url.path == "/groups/post":
            return httpx.Response(200, json={"group": body["group"], "motive": "M-1", "opened": True, "author": "User",
                                             "line": f"M-1 #{body['kind']} @{body['to'][0]}: {body['text']}"})
        if req.url.path == "/groups/close":
            return httpx.Response(200, json={"motive": body["motive"], "open": False, "conclusion": body["conclusion"]})
        return httpx.Response(404, json={"error": "not found"})

    monkeypatch.setenv("AUTOMATU_GROUPS_URL", "https://knowledge-desk.example.run.app")
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKEN", "tok-cloud-owner")
    monkeypatch.setattr(gmod, "HTTP_TRANSPORT", httpx.MockTransport(handler))

    tc = TestClient(app)
    assert tc.get("/api/groups").json() == {"up": True, "note": "", "groups": []}
    j = tc.post("/api/groups/make", json={"name": "cloud_chat", "members": ["A", "B"]}, headers=PAGE).json()
    assert j["problem"] == "" and j["groups"][0]["group"] == "cloud_chat"
    bad = tc.post("/api/groups/make", json={"name": "dup", "members": ["A"]}, headers=PAGE).json()
    assert "already a group called dup" in bad["problem"] and bad["done"] is None
    j = tc.post("/api/groups/add", json={"group": "cloud_chat", "members": ["C"], "codes": {"C": "synth-url-33"}}, headers=PAGE).json()
    assert len(j["groups"][0]["members"]) == 3 and j["groups"][0]["members"][2]["has_code"] is True
    j = tc.post("/api/groups/code", json={"group": "cloud_chat", "name": "A", "code": "synth-url-11"}, headers=PAGE).json()
    assert j["problem"] == "" and j["groups"][0]["members"][0]["has_code"] is True
    j = tc.post("/api/groups/remove", json={"group": "cloud_chat", "name": "C"}, headers=PAGE).json()
    assert j["problem"] == "" and [m["name"] for m in j["groups"][0]["members"]] == ["A", "B"]
    j = tc.post("/api/groups/post", json={"group": "cloud_chat", "text": "Hi", "kind": "Raise", "to": ["A"]}, headers=PAGE).json()
    assert j["done"]["line"] == "M-1 #Raise @A: Hi"
    j = tc.post("/api/groups/close", json={"group": "cloud_chat", "motive": "M-1", "conclusion": "Done."}, headers=PAGE).json()
    assert j["done"]["open"] is False and j["done"]["conclusion"] == "Done."
    assert all(auth == "Bearer tok-cloud-owner" for _, _, auth in seen)

    # Bad token surfaces cleanly without crashing the page
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKEN", "wrong-tok")
    ov = tc.get("/api/groups").json()
    assert ov["up"] is False and "bearer token" in ov["note"]

    # Cloud showcase mode returns a static read-only mock chat (zero real groups leaked) and keeps POST blocked
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKEN", "tok-cloud-owner")
    ov_cloud = tc.get("/api/groups").json()
    assert ov_cloud["up"] is True and ov_cloud["mock"] is True
    assert [g["group"] for g in ov_cloud["groups"]] == ["Demo_Builder_Chat"]
    assert all(m["has_code"] is True for m in ov_cloud["groups"][0]["members"])
    assert "cloud_chat" not in str(ov_cloud)
    assert tc.post("/api/groups/make", json={"name": "x", "members": ["A"]}, headers=PAGE).status_code == 403
    assert tc.post("/api/groups/code", json={"name": "A", "code": "synth-cloud-11"}, headers=PAGE).status_code == 403
    assert tc.post("/api/groups/remove", json={"group": "x", "name": "A"}, headers=PAGE).status_code == 403
