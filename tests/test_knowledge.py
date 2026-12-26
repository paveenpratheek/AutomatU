"""The Knowledge Desk tab (box 25): Knowledge Desk read with AutomatU's token,
and a desk created, changed or removed passed on from AutomatU's own page.
Knowledge Desk is played by a mock transport here."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from automatu import knowledge

DESK = {"slug": "portfolio", "version": 1, "name": "Portfolio", "role": "Builds the portfolio page", "owner": "portfolio",
        "main_canvas": "Portfolio", "attached": ["Resume"], "created_at": "2026-11-12T09:00:00Z",
        "changed_at": "2026-11-12T09:00:00Z", "sitting": []}


@pytest.fixture
def kd(tmp_path, monkeypatch):
    (tmp_path / "tokens.json").write_text(json.dumps({"automatu": "tok-a"}), encoding="utf8")
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKENS", str(tmp_path / "tokens.json"))
    monkeypatch.setenv("AUTOMATU_KNOWLEDGE_DESK", "http://kd:2")
    seen = []

    def handle(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers.get("authorization"), req.content))
        if req.headers.get("authorization") != "Bearer tok-a":
            return httpx.Response(401)
        if req.url.path == "/knowledge/desks":
            return httpx.Response(200, json={"desks": [DESK]})
        if req.url.path == "/knowledge/tracking":
            return httpx.Response(200, json={"tracked": []})
        if req.url.path == "/knowledge/canvases":
            return httpx.Response(200, json={"canvases": [{"canvas": "Proj", "boxes": 3, "updated_at": "2026-11-12T08:00:00Z"}]})
        if req.url.path == "/knowledge/desks/create":
            b = json.loads(req.content)
            if b.get("main_canvas") == "Secret":
                return httpx.Response(200, json={"done": False, "problem": "not in AutomatU: Secret"})
            return httpx.Response(200, json={"done": True, "desk": "portfolio", "version": 1})
        return httpx.Response(404)
    return httpx.MockTransport(handle), seen


def test_the_tab_reads_the_desks_tracking_and_index_with_automatus_token(kd):
    t, seen = kd
    ov = asyncio.run(knowledge.overview(t))
    assert ov["up"] and ov["desks"][0]["name"] == "Portfolio" and ov["canvases"][0]["boxes"] == 3
    assert {a for _, _, a, _ in seen} == {"Bearer tok-a"} and all(m == "GET" for m, *_ in seen)
    from automatu.models import KdOverview
    assert KdOverview.model_validate(ov).desks[0].main_canvas == "Portfolio"


def test_a_knowledge_desk_that_is_down_or_older_is_said_so(monkeypatch, kd):
    def down(req):
        raise httpx.ConnectError("refused")
    note = asyncio.run(knowledge.overview(httpx.MockTransport(down)))["note"]
    assert "not running" in note and "/start knowledge" in note
    old = httpx.MockTransport(lambda req: httpx.Response(404))
    assert "older" in asyncio.run(knowledge.overview(old))["note"]
    assert "older" in asyncio.run(knowledge.change_desk("create", {}, old))["problem"]


def test_a_desk_is_passed_on_and_knowledge_desk_says_whether_it_took_it(kd):
    t, seen = kd
    ok = asyncio.run(knowledge.change_desk("create", {"name": "Portfolio", "role": "r", "main_canvas": "Portfolio"}, t))
    assert ok == {"done": True, "desk": "portfolio", "version": 1, "problem": None}
    no = asyncio.run(knowledge.change_desk("create", {"name": "N", "role": "r", "main_canvas": "Secret"}, t))
    assert no["done"] is False and "Secret" in no["problem"]
    assert asyncio.run(knowledge.change_desk("drop", {}, t))["done"] is False


def test_only_automatus_own_page_may_create_a_desk(store, monkeypatch):
    from fastapi.testclient import TestClient

    from automatu.serve import app

    async def passed(action, body):
        return {"done": True, "desk": "portfolio", "version": 1}
    monkeypatch.setattr(knowledge, "change_desk", passed)
    c = TestClient(app)
    body = {"name": "Portfolio", "role": "r", "main_canvas": "Portfolio"}
    assert c.post("/api/kd/desks/create", json=body, headers={"origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/kd/desks/create", json=body, headers={"origin": "http://testserver"}).json()["done"] is True


def test_flows_runs_and_monitoring_are_read_and_passed_on_with_automatus_token(tmp_path, monkeypatch):
    (tmp_path / "tokens.json").write_text(json.dumps({"automatu": "tok-a"}), encoding="utf8")
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKENS", str(tmp_path / "tokens.json"))
    monkeypatch.setenv("AUTOMATU_KNOWLEDGE_DESK", "http://kd:2")
    seen = []

    def handle(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.url.params.get("desk"), req.headers.get("authorization")))
        if req.url.path == "/knowledge/flows":
            return httpx.Response(200, json={"desk": "portfolio", "steps": {}, "rules": [], "flows": [], "runs": []})
        if req.url.path == "/knowledge/flows/save":
            return httpx.Response(200, json={"saved": False, "problems": ["a flow starts by reading the Main canvas"]})
        if req.url.path == "/knowledge/runs/r-1/answer":
            return httpx.Response(200, json={"done": True, "run": "r-1", "state": "waiting_agent"})
        if req.url.path == "/knowledge/traces":
            return httpx.Response(200, json={"sessions": [{"desk": "portfolio"}], "calls": [], "note": "n"})
        if req.url.path == "/knowledge/a2a":
            return httpx.Response(200, json={"tasks": [{"desk": "resume-maker", "caller": "main-agent"}]})
        return httpx.Response(404)
    t = httpx.MockTransport(handle)
    assert asyncio.run(knowledge.flows("portfolio", t))["desk"] == "portfolio"
    assert asyncio.run(knowledge.save_flow({"desk": "portfolio", "name": "x", "steps": []}, t))["problems"]
    assert asyncio.run(knowledge.answer_run("r-1", True, t)) == {"done": True, "state": "waiting_agent", "problem": None}
    assert asyncio.run(knowledge.answer_run("../x", True, t))["done"] is False
    mon = asyncio.run(knowledge.monitoring(None, t))
    assert mon["up"] and mon["sessions"][0]["desk"] == "portfolio" and mon["tasks"][0]["caller"] == "main-agent"
    assert {a for *_, a in seen} == {"Bearer tok-a"}
    assert ("GET", "/knowledge/flows", "portfolio", "Bearer tok-a") in seen


def test_only_automatus_own_page_may_save_a_flow_or_answer_a_stop(store, monkeypatch):
    from fastapi.testclient import TestClient

    from automatu.serve import app

    async def saved(body):
        return {"saved": True, "version": 1, "problems": []}

    async def answered(run, yes):
        return {"done": True, "state": "waiting_agent"}
    monkeypatch.setattr(knowledge, "save_flow", saved)
    monkeypatch.setattr(knowledge, "answer_run", answered)
    c = TestClient(app)
    for path, body in (("/api/kd/flows/save", {"desk": "portfolio", "name": "x", "steps": []}), ("/api/kd/runs/answer", {"run": "r-1", "yes": True})):
        assert c.post(path, json=body, headers={"origin": "http://evil.example"}).status_code == 403
        assert c.post(path, json=body, headers={"origin": "http://testserver"}).status_code == 200


def test_a_question_is_put_to_knowledge_desk_over_a2a_and_its_cited_answer_comes_back(kd):
    """The Ask section: an A2A SendMessage with AutomatU's token and the A2A
    version, built work only by default; the answer is the task's data part."""
    sent = []
    answer = {"question": "q", "only": "built", "sentences": [{"text": "Pydantic models", "hex": "h:AutomatU/tm-1/14. Typed data",
              "address": "AutomatU Build Plan (totem) > 14. Typed data", "status": "built"}],
              "passages": [{"hex": "h:AutomatU/tm-1/14. Typed data", "address": "AutomatU Build Plan (totem) > 14. Typed data"}]}

    def handle(req):
        sent.append((req.url.path, req.headers.get("authorization"), req.headers.get("a2a-version"), json.loads(req.content)))
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"task": {"id": "t1", "status": {"state": "TASK_STATE_COMPLETED"},
                                         "artifacts": [{"artifactId": "a1", "parts": [{"data": answer}]}]}}})
    a = asyncio.run(knowledge.ask("  What did I build with Pydantic? ", "built", httpx.MockTransport(handle)))
    path, auth, ver, body = sent[0]
    assert (path, auth, ver, body["method"]) == ("/", "Bearer tok-a", "1.0", "SendMessage")
    assert body["params"]["message"]["parts"] == [{"data": {"question": "What did I build with Pydantic?", "only": "built"}}]
    assert a["sentences"][0]["hex"] == "h:AutomatU/tm-1/14. Typed data" and a["only"] == "built" and len(a["passages"]) == 1
    asyncio.run(knowledge.ask("plans too", None, httpx.MockTransport(handle)))
    assert sent[1][3]["params"]["message"]["parts"] == [{"data": {"question": "plans too"}}]


def test_an_ask_that_cannot_be_answered_says_why(kd):
    def down(req):
        raise httpx.ConnectError("refused")
    assert "not running" in asyncio.run(knowledge.ask("q", "built", httpx.MockTransport(down)))["error"]
    assert asyncio.run(knowledge.ask("   ", "built", httpx.MockTransport(down)))["error"] == "ask a question"
    refused = httpx.MockTransport(lambda req: httpx.Response(401))
    assert "refused" in asyncio.run(knowledge.ask("q", "built", refused))["error"]
    rpc = httpx.MockTransport(lambda req: httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "index not ready"}}))
    assert asyncio.run(knowledge.ask("q", "built", rpc))["error"] == "index not ready"
    failed = httpx.MockTransport(lambda req: httpx.Response(200, json={"result": {"task": {"status": {"state": "TASK_STATE_FAILED",
                                 "message": {"parts": [{"text": "the embedder is down"}]}}}}}))
    assert asyncio.run(knowledge.ask("q", "built", failed))["error"] == "the embedder is down"


def test_a_slow_knowledge_desk_is_told_from_one_that_is_not_running(kd):
    """The page polls every few seconds: a slow answer must not read as 'not
    running', and a late tracking answer must not take the desks with it."""
    def answer(slow_path=None, refuse=False):
        def handle(req):
            if refuse:
                raise httpx.ConnectError("refused")
            if req.url.path == slow_path:
                raise httpx.ReadTimeout("slow")
            return {"/knowledge/desks": httpx.Response(200, json={"desks": [DESK]}),
                    "/knowledge/tracking": httpx.Response(200, json={"tracked": []}),
                    "/knowledge/canvases": httpx.Response(200, json={"canvases": []})}[req.url.path]
        return httpx.MockTransport(handle)
    late = asyncio.run(knowledge.overview(answer("/knowledge/tracking")))
    assert late["up"] and late["tracking_late"] and late["desks"][0]["name"] == "Portfolio" and late["tracking"] == []
    slow = asyncio.run(knowledge.overview(answer("/knowledge/desks")))
    assert (slow["up"], slow["slow"], slow["note"]) == (False, True, "Knowledge Desk did not answer in time")
    down = asyncio.run(knowledge.overview(answer(refuse=True)))
    assert (down["up"], down["slow"]) == (False, False) and "not running" in down["note"]
    from automatu.models import KdOverview
    assert KdOverview.model_validate(late).tracking_late and KdOverview.model_validate(slow).slow
