"""Tests for Cloud Hex Agents (Vertex AI Gemini Flash via adk-desk), static mock
Agent Chat, independent pass budgets, and pass-gated budgeted remote Showcase
MCP over Streamable HTTP (t-ae91ac2916, t-38a907e827, t-1c7ca5ec95)."""
from __future__ import annotations

import asyncio
import json
import smtplib
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _clean_cloud_tables(store):
    store.db().execute("DELETE FROM cloud_hex_chat")
    store.db().execute("DELETE FROM demo_pass")
    yield
    store.db().execute("DELETE FROM cloud_hex_chat")
    store.db().execute("DELETE FROM demo_pass")


def _sample_showcase(extra_boxes: int = 0) -> dict:
    boxes = [
        {
            "name": "1. Sources",
            "items": [
                {
                    "type": "note",
                    "label": "Note",
                    "name": "Internal secret note",
                    "text": "SECRET_INNER_NOTE_777 inside automatu/secret_impl.py",
                }
            ],
            "boxes": [],
        },
        {
            "name": "2. Alignment",
            "items": [
                {
                    "type": "note",
                    "label": "Note",
                    "name": "Details",
                    "text": "SECRET_INNER_NOTE_777 alignment math",
                }
            ],
            "boxes": [],
        },
    ]
    for i in range(extra_boxes):
        boxes.append({
            "name": f"{i + 3}. Extended architecture milestone section title number {i + 3} with extra words",
            "items": [{"type": "note", "label": "Note", "name": "Secret", "text": "SECRET_INNER_NOTE_777"}],
            "boxes": [],
        })
    return {
        "version": 1,
        "made_at": "2026-12-02T10:00:00+00:00",
        "canvases": ["AutomatU", "Work Desks"],
        "repos": [{"name": "Project AutomatU", "head": "abc1234", "map": 10}],
        "problems": [],
        "answers": {
            "repos": {"repos": [{"repo": "Project AutomatU", "canvas": "AutomatU", "id": 10}]},
            "canvases": {
                "canvases": [
                    {
                        "name": "AutomatU",
                        "agent": True,
                        "repos": [{"repo": "Project AutomatU", "name": "Project AutomatU", "totem": "Plan"}],
                        "totems": [
                            {
                                "id": "tm-au",
                                "name": "AutomatU Build Plan",
                                "owner": "builder",
                                "text": "SECRET_TOTEM_TEXT_888",
                                "items": [],
                                "boxes": boxes,
                                "subs": [
                                    {
                                        "name": "Google Cloud readiness",
                                        "text": "SECRET_SUB_TEXT_999",
                                        "items": [],
                                        "boxes": [{"name": "35. Enterprise Google Cloud deployment", "items": [], "boxes": []}],
                                    }
                                ],
                                "links": [],
                            }
                        ],
                    },
                    {
                        "name": "Work Desks",
                        "agent": True,
                        "repos": [{"repo": "Project WorkDesk", "name": "Project WorkDesk", "totem": "Plan"}],
                        "totems": [
                            {
                                "id": "tm-wd",
                                "name": "Work Desks Build Plan",
                                "owner": "builder",
                                "text": "",
                                "items": [],
                                "boxes": [{"name": "1. Knowledge Desk", "items": [], "boxes": []}],
                                "subs": [],
                                "links": [],
                            }
                        ],
                    },
                ]
            },
        },
    }


def _ingest_sample(tmp_path, extra_boxes: int = 0) -> None:
    from automatu.showcase import ingest

    f = tmp_path / f"showcase_{extra_boxes}.json"
    f.write_text(json.dumps(_sample_showcase(extra_boxes=extra_boxes)), encoding="utf-8")
    ingest(str(f))


class _FakeSMTP:
    sent: list[object] = []

    def __init__(self, host, port, timeout=5):
        self.host = host
        self.port = port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.user = user

    def send_message(self, msg):
        type(self).sent.append(msg)


def _patch_smtp(monkeypatch) -> list[object]:
    _FakeSMTP.sent = []
    monkeypatch.setattr(smtplib, "SMTP_SSL", _FakeSMTP)
    monkeypatch.setenv("AUTOMATU_SMTP_USER", "alerts@example.com")
    monkeypatch.setenv("AUTOMATU_SMTP_PASSWORD", "app-secret-pass")
    monkeypatch.setenv("AUTOMATU_ALERT_EMAIL_TO", "owner@example.com")
    return _FakeSMTP.sent


def test_independent_pass_budgets_and_cli_flags(store, capsys, monkeypatch):
    from automatu.cli import main
    from automatu.passes import consume_agent_run, consume_run, list_passes, pass_status, redeem_pass

    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.example.run.app")

    assert main([
        "pass", "create",
        "--label", "Panel Reviewer",
        "--runs", "2",
        "--agent-runs", "3",
        "--mcp-calls", "4",
        "--mcp-chars", "3200",
    ]) == 0
    out = capsys.readouterr().out
    assert "2 runs, 3 agent, 4 mcp/3200 chars" in out
    assert "MCP endpoint: https://automatu-demo.example.run.app/mcp" in out
    code = next(tok for tok in out.split() if tok.startswith("AU-") and not tok.endswith("****"))

    rows = list_passes()
    assert len(rows) == 1
    assert rows[0]["max_runs"] == 2
    assert rows[0]["max_agent_runs"] == 3
    assert rows[0]["max_mcp_calls"] == 4
    assert rows[0]["max_mcp_chars"] == 3200

    status, tok = redeem_pass(code, async_notify=False)
    assert status["remaining"] == 2
    assert status["agent_remaining"] == 3
    assert status["mcp_calls_remaining"] == 4
    assert status["mcp_chars_remaining"] == 3200
    assert status["mcp_url"] == "https://automatu-demo.example.run.app/mcp"

    # Spend all 3 Hex Agent runs; Ask's 2 runs remain untouched.
    for i in range(3):
        st = consume_agent_run(tok, "AutomatU", f"Q{i + 1}", async_notify=False)
        assert st["agent_remaining"] == 2 - i
        assert st["remaining"] == 2
    with pytest.raises(ValueError, match="used all 3 of its Cloud Hex Agent questions"):
        consume_agent_run(tok, "AutomatU", "Q4", async_notify=False)

    # Knowledge Desk Ask still has both of its runs available.
    st1 = consume_run(tok, "Ask 1", "built", async_notify=False)
    assert st1["remaining"] == 1 and st1["agent_remaining"] == 0
    st2 = consume_run(tok, "Ask 2", "built", async_notify=False)
    assert st2["remaining"] == 0 and st2["unlocked"] is True
    assert pass_status(tok, cloud=True)["unlocked"] is True


def test_mock_agent_chat_in_cloud_mode_never_leaks_real_groups(store, monkeypatch):
    from automatu.passes import create_pass
    from automatu.serve import app

    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.example.run.app")
    c = TestClient(app)
    hdr = {"Origin": "https://automatu-demo.example.run.app"}

    # Both before and after unlocking a pass, GET /api/groups serves only the static mock chat.
    for unlocked in (False, True):
        if unlocked:
            p = create_pass("Mock Chat Tester")
            assert c.post("/api/pass/redeem", json={"code": p["code"]}, headers=hdr).json()["ok"] is True
        r = c.get("/api/groups")
        assert r.status_code == 200
        j = r.json()
        assert j["up"] is True and j["mock"] is True
        assert [g["group"] for g in j["groups"]] == ["Demo_Builder_Chat"]
        motives = j["groups"][0]["motives"]
        assert [(m["motive"], m["open"]) for m in motives] == [("M-2", True), ("M-1", False)]
        assert any(line["author"] == "User" for line in motives[1]["lines"])
        assert motives[1]["conclusion"]
        raw = r.text
        for private_name in ("AutomatU_Chat", "AutomatU_Local", "AutomatU_GCloud"):
            assert private_name not in raw
        for path, body in [
            ("/api/groups/make", {"name": "g", "members": ["a"]}),
            ("/api/groups/add", {"group": "Demo_Builder_Chat", "members": ["b"]}),
            ("/api/groups/post", {"group": "Demo_Builder_Chat", "text": "hi", "kind": "Discuss", "to": ["Local_Builder"]}),
            ("/api/groups/close", {"group": "Demo_Builder_Chat", "motive": "M-2", "conclusion": "no"}),
        ]:
            assert c.post(path, json=body, headers=hdr).status_code == 403


def test_cloud_hex_agents_gemini_flash_3_question_limit_and_alerts(store, tmp_path, monkeypatch):
    from automatu import cloud_agent
    from automatu.passes import create_pass
    from automatu.serve import app

    _ingest_sample(tmp_path)
    sent = _patch_smtp(monkeypatch)
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.example.run.app")
    monkeypatch.setenv("AUTOMATU_DESKS", "https://knowledge-desk.example.run.app,https://adk-desk.example.run.app")
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKEN", "tok-cloud-adk")
    monkeypatch.setattr(cloud_agent, "ASYNC_NOTIFY", False)

    adk_calls: list[dict] = []

    def adk_handler(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "adk-desk.example.run.app"
        assert req.headers.get("authorization") == "Bearer tok-cloud-adk"
        assert req.headers.get("a2a-version") == "1.0"
        payload = json.loads(req.content.decode("utf-8"))
        data = payload["params"]["message"]["parts"][0]["data"]
        adk_calls.append(data)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": payload["id"],
                "result": {
                    "task": {
                        "id": "t-adk-1",
                        "status": {"state": "TASK_STATE_COMPLETED"},
                        "artifacts": [
                            {
                                "artifactId": "answer",
                                "parts": [
                                    {
                                        "data": {
                                            "skill": "project-qa",
                                            "question": data["question"],
                                            "answer": "AutomatU aligns code regions to plan boxes using embeddings [h:AutomatU/tm-au/2. Alignment].",
                                            "hexes": ["h:AutomatU/tm-au/2. Alignment"],
                                            "tries": 1,
                                            "checked": True,
                                            "trace_id": "trace-abc",
                                        }
                                    }
                                ],
                            }
                        ],
                    }
                },
            },
        )

    monkeypatch.setattr(cloud_agent, "HTTP_TRANSPORT", httpx.MockTransport(adk_handler))

    c = TestClient(app)
    hdr = {"Origin": "https://automatu-demo.example.run.app"}

    # 1. Unauthenticated visitor cannot deploy or chat (zero adk-desk calls).
    v0 = c.get("/api/desk-agents", params={"canvas": "AutomatU"}).json()
    assert v0["desk"] is None and "pass code" in v0["note"].lower() and "read-only" in v0["note"].lower()
    assert c.post("/api/desk-agents/choose", json={"canvas": "AutomatU", "agent": "gemini", "model": "gemini-3-flash-preview", "folder": ""}, headers=hdr).status_code == 403
    assert c.post("/api/desk-agents/send", json={"canvas": "AutomatU", "text": "Hello"}, headers=hdr).status_code == 403
    assert c.get("/api/desk-agents/cards").json() == {"agents": []}
    assert adk_calls == []

    # 2. Unlock pass and inspect Gemini-only options.
    p = create_pass("Cloud Agent Reviewer", max_runs=3, max_agent_runs=3)
    assert c.post("/api/pass/redeem", json={"code": p["code"]}, headers=hdr).json()["ok"] is True

    v1 = c.get("/api/desk-agents", params={"canvas": "AutomatU"}).json()
    assert v1["desk"]["main_canvas"] == "AutomatU"
    assert list(v1["models"].keys()) == ["gemini"]
    assert v1["models"]["gemini"][0]["id"] == "gemini-3-flash-preview"
    assert v1["cloud_pass"]["agent_remaining"] == 3

    # Attempting to place claude or agy is refused with 403.
    assert c.post("/api/desk-agents/choose", json={"canvas": "AutomatU", "agent": "claude", "model": "x", "folder": ""}, headers=hdr).status_code == 403
    assert c.post("/api/desk-agents/choose", json={"canvas": "AutomatU", "agent": "agy", "model": "x", "folder": ""}, headers=hdr).status_code == 403

    # Place Gemini Flash agent.
    placed = c.post(
        "/api/desk-agents/choose",
        json={"canvas": "AutomatU", "agent": "gemini", "model": "gemini-3-flash-preview", "folder": ""},
        headers=hdr,
    )
    assert placed.status_code == 200
    assert placed.json()["agent"]["agent"] == "gemini"
    assert placed.json()["agent"]["model"] == "gemini-3-flash-preview"
    assert [a["canvas"] for a in c.get("/api/desk-agents/cards").json()["agents"]] == ["AutomatU"]

    # Another unauthenticated session cannot see this session's placed agent or chat.
    other = TestClient(app)
    assert other.get("/api/desk-agents/cards").json() == {"agents": []}

    # 3. Ask 3 questions -> all succeed, alert emails fire, Ask runs stay untouched at 3.
    for i in range(1, 4):
        res = c.post("/api/desk-agents/send", json={"canvas": "AutomatU", "text": f"How does part {i} work?"}, headers=hdr)
        assert res.status_code == 200
        body = res.json()
        assert body["cloud_pass"]["agent_remaining"] == 3 - i
        assert body["cloud_pass"]["remaining"] == 3
        assert len(body["messages"]) == 2 * i
        assert "[h:AutomatU/tm-au/2. Alignment]" in body["messages"][-1]["text"]
    assert len(adk_calls) == 3
    assert all(call["skill"] == "project-qa" and "Canvas focus: AutomatU" in call["question"] for call in adk_calls)
    agent_emails = [m for m in sent if "Cloud Hex Agent question" in m["Subject"]]
    assert len(agent_emails) == 3
    assert "How does part 1 work?" in agent_emails[0].get_content()

    # 4. 4th question is refused (409) without calling adk-desk.
    r4 = c.post("/api/desk-agents/send", json={"canvas": "AutomatU", "text": "Fourth question"}, headers=hdr)
    assert r4.status_code == 409
    assert "used all 3" in r4.json()["detail"]
    assert len(adk_calls) == 3

    # 5. Detach clears the placed agent and chat.
    det = c.post("/api/desk-agents/detach", json={"canvas": "AutomatU"}, headers=hdr)
    assert det.status_code == 200 and det.json()["agent"] is None and det.json()["messages"] == []
    assert c.get("/api/desk-agents/cards").json() == {"agents": []}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run_uvicorn_bg(app, port: int):
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(cfg)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            with httpx.Client(timeout=1.0) as client:
                if client.get(f"http://127.0.0.1:{port}/healthz").status_code == 200:
                    return server, th
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("uvicorn did not start in time")


def test_remote_showcase_mcp_streamable_http_auth_tools_and_budgets(store, tmp_path, monkeypatch):
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from automatu import cloud_mcp, knowledge
    from automatu.passes import create_pass, revoke_pass
    from automatu.serve import app

    _ingest_sample(tmp_path, extra_boxes=45)
    sent = _patch_smtp(monkeypatch)
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.example.run.app")
    monkeypatch.setattr(cloud_mcp, "ASYNC_NOTIFY", False)

    async def fake_ask(q: str, only: str | None = "built"):
        assert only == "built"
        return {
            "question": q,
            "only": "built",
            "sentences": [
                {"text": f"Built sentence {i} about AutomatU architecture.", "hex": f"h:AutomatU/tm-au/{i}. Box"}
                for i in range(1, 6)
            ],
            "passages": [],
        }

    monkeypatch.setattr(knowledge, "ask", fake_ask)

    port = _free_port()
    server, th = _run_uvicorn_bg(app, port)
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. Missing or wrong pass code -> HTTP 401 before MCP handshake.
        with httpx.Client(timeout=5.0) as hc:
            assert hc.post(f"{base}/mcp", json={}).status_code == 401
            assert hc.post(f"{base}/mcp", json={}, headers={"Authorization": "Bearer AU-XXXX-XXXX"}).status_code == 401

        p = create_pass("MCP Recruiter", max_runs=3, max_agent_runs=3, max_mcp_calls=5, max_mcp_chars=6000)

        async def exercise_main_pass():
            headers = {"Authorization": f"Bearer {p['code']}"}
            async with httpx.AsyncClient(headers=headers, timeout=10.0) as hc:
                async with streamable_http_client(f"{base}/mcp", http_client=hc) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()

                        # Only the 3 high-level read-only tools are exposed.
                        tools = await session.list_tools()
                        names = {t.name for t in tools.tools}
                        assert names == {"canvases", "outline", "ask"}

                        # Call 1: canvases()
                        r1 = await session.call_tool("canvases", {})
                        assert not r1.is_error
                        t1 = r1.content[0].text
                        assert "AutomatU" in t1 and "Work Desks" in t1
                        assert len(t1) <= 1500
                        assert "4/5 calls left" in t1

                        # Call 2: outline("AutomatU") — large box list truncated strictly <= 1500 chars, zero inner notes!
                        r2 = await session.call_tool("outline", {"canvas": "AutomatU"})
                        assert not r2.is_error
                        t2 = r2.content[0].text
                        assert "1. Sources" in t2
                        assert "SECRET_INNER_NOTE_777" not in t2
                        assert "secret_impl.py" not in t2
                        assert "SECRET_TOTEM_TEXT_888" not in t2
                        assert len(t2) <= 1500
                        assert "truncated" in t2
                        assert "3/5 calls left" in t2

                        # Call 3: ask() — capped to top 3 built-work citations, <= 1500 chars.
                        r3 = await session.call_tool("ask", {"question": "How does AutomatU align code?", "canvas": "AutomatU"})
                        assert not r3.is_error
                        t3 = r3.content[0].text
                        assert "Built sentence 1" in t3 and "Built sentence 3" in t3
                        assert "Built sentence 4" not in t3
                        assert len(t3) <= 1500
                        assert "2/5 calls left" in t3

                        # Calls 4 and 5 exhaust the 5-call limit.
                        assert not (await session.call_tool("canvases", {})).is_error
                        assert not (await session.call_tool("canvases", {})).is_error

                        # Call 6 is blocked by call cap!
                        r6 = await session.call_tool("canvases", {})
                        assert r6.is_error
                        assert "call limit reached" in r6.content[0].text.lower()

        asyncio.run(exercise_main_pass())

        mcp_emails = [m for m in sent if "Showcase MCP" in m["Subject"]]
        assert len(mcp_emails) == 5

        # 2. Cumulative char cap (max_mcp_chars = 600) strictly bounds total returned chars across calls.
        p_small = create_pass("Tight Char Pass", max_runs=3, max_agent_runs=3, max_mcp_calls=5, max_mcp_chars=600)

        async def exercise_char_cap():
            headers = {"Authorization": f"Bearer {p_small['code']}"}
            total_chars = 0
            async with httpx.AsyncClient(headers=headers, timeout=10.0) as hc:
                async with streamable_http_client(f"{base}/mcp", http_client=hc) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        r1 = await session.call_tool("outline", {"canvas": "AutomatU"})
                        assert not r1.is_error
                        total_chars += len(r1.content[0].text)
                        assert total_chars <= 600
                        # All 600 chars were consumed by the truncated outline; next call must be refused!
                        r2 = await session.call_tool("canvases", {})
                        assert r2.is_error
                        assert "character budget reached" in r2.content[0].text.lower()

        asyncio.run(exercise_char_cap())

        # 3. Revoking a pass kills remote MCP immediately (HTTP 401).
        revoke_pass(p_small["hint"])
        with httpx.Client(timeout=5.0) as hc:
            res_rev = hc.post(f"{base}/mcp", json={}, headers={"Authorization": f"Bearer {p_small['code']}"})
            assert res_rev.status_code == 401 and "revoked" in res_rev.text.lower()

        # 4. In local mode, /mcp returns 404.
        monkeypatch.setenv("AUTOMATU_MODE", "local")
        with httpx.Client(timeout=5.0) as hc:
            assert hc.post(f"{base}/mcp", json={}, headers={"Authorization": f"Bearer {p['code']}"}).status_code == 404
    finally:
        server.should_exit = True
        th.join(timeout=5)
