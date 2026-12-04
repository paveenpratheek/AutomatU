"""Tests for one-time demo passes and email alerts in cloud showcase mode
(box 34, t-e19876826c, t-b4091b773e)."""
from __future__ import annotations

import json
import pytest


def test_create_list_and_revoke_passes(store):
    from automatu.passes import create_pass, list_passes, redeem_pass, revoke_pass

    p = create_pass("Google AI Engineer Recruiter", max_runs=3)
    assert p["code"].startswith("AU-") and len(p["code"]) == 12
    assert p["hint"].startswith("AU-") and p["hint"].endswith("-****")
    assert p["max_runs"] == 3 and p["remaining"] == 3

    # The raw code is never stored in Postgres, only its SHA-256 hash.
    rows = store.db().execute("SELECT code_hash, hint, label FROM demo_pass").fetchall()
    assert len(rows) == 1
    assert p["code"] not in rows[0][0] and len(rows[0][0]) == 64

    listed = list_passes()
    assert len(listed) == 1
    assert listed[0]["status"] == "unused" and listed[0]["label"] == "Google AI Engineer Recruiter"

    rev = revoke_pass(p["hint"])
    assert rev["status"] == "revoked" and rev["remaining"] == 0
    with pytest.raises(ValueError, match="revoked"):
        redeem_pass(p["code"], async_notify=False)


def test_cloud_mode_keeps_maps_open_and_gates_live_ask_with_pass_runs(store, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import automatu.knowledge as knowledge
    from automatu.passes import create_pass
    from automatu.serve import app
    from automatu.showcase import ingest

    snap = {
        "version": 1,
        "made_at": "2026-11-23T10:00:00+00:00",
        "canvases": ["Plan"],
        "repos": [{"name": "Project R", "head": "abc", "map": 7}],
        "problems": [],
        "answers": {
            "repos": {"repos": [{"repo": "Project R", "canvas": "Plan", "id": 7}]},
            "canvases": {"canvases": [{"name": "Plan", "agent": True, "totems": [], "repos": []}]},
            "code|Project R": {"run": {"id": 7, "repo": "Project R"}, "regions": {}, "commits": {}, "thoughts": {}},
        },
    }
    f = tmp_path / "showcase.json"
    f.write_text(json.dumps(snap), encoding="utf-8")
    ingest(str(f))

    asked: list[tuple[str, str | None]] = []

    async def fake_ask(q: str, only: str | None = "built"):
        asked.append((q, only))
        return {
            "question": q,
            "only": only,
            "sentences": [{"text": "Each box has a lasting hex.", "hex": "h:Plan/tm-1/1. Box", "status": "built"}],
            "passages": [{"hex": "h:Plan/tm-1/1. Box", "address": "Plan (totem) > 1. Box"}],
        }

    monkeypatch.setattr(knowledge, "ask", fake_ask)
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.a.run.app")

    c = TestClient(app)

    # 1. Without a pass, cloud routes serve the representation skeleton (HTTP 200) and pass status is locked.
    assert c.get("/api/canvases").status_code == 200
    assert c.get("/api/repos").status_code == 200
    assert c.get("/api/code", params={"repo": "Project R"}).status_code == 200
    assert c.get("/api/pass").json() == {
        "required": True,
        "unlocked": False,
        "active": False,
        "label": "",
        "hint": "",
        "used_runs": 0,
        "max_runs": 0,
        "remaining": 0,
    }

    # 2. Live query without a pass is refused without calling Knowledge Desk.
    r0 = c.get("/api/kd/ask", params={"q": "How do hex citations work?"}).json()
    assert r0["need_pass"] is True
    assert "pass code" in r0["error"].lower()
    assert asked == []

    # 3. Redeeming from an untrusted origin is refused by _own_page; redeeming from own page unlocks for 1 hour.
    p = create_pass("Recruiter Demo", max_runs=2)
    assert c.post("/api/pass/redeem", json={"code": p["code"]}, headers={"Origin": "https://evil.example"}).status_code == 403
    red = c.post(
        "/api/pass/redeem",
        json={"code": p["code"]},
        headers={"Origin": "https://automatu-demo.a.run.app"},
    )
    assert red.status_code == 200 and red.json()["ok"] is True
    assert red.json()["unlocked"] is True and red.json()["remaining"] == 2

    # Another browser session cannot hijack an already-redeemed one-time pass code.
    other = TestClient(app)
    hijack = other.post(
        "/api/pass/redeem",
        json={"code": p["code"]},
        headers={"Origin": "https://automatu-demo.a.run.app"},
    ).json()
    assert hijack["ok"] is False and "another session" in hijack["error"]

    # 4. Two live runs succeed and count down remaining runs 1 -> 0; the 3rd is refused.
    r1 = c.get("/api/kd/ask", params={"q": "First question"}).json()
    assert len(r1["sentences"]) == 1 and r1["pass"]["remaining"] == 1 and r1["pass"]["unlocked"] is True
    r2 = c.get("/api/kd/ask", params={"q": "Second question", "only": "all"}).json()
    assert len(r2["sentences"]) == 1 and r2["pass"]["remaining"] == 0 and r2["pass"]["exhausted"] is True
    assert r2["pass"]["unlocked"] is True
    assert len(asked) == 2

    r3 = c.get("/api/kd/ask", params={"q": "Third question"}).json()
    assert r3["need_pass"] is True and "used all 2" in r3["error"]
    assert len(asked) == 2

    # Maps remain unlocked for the rest of the 1-hour session even after all live Ask runs are spent.
    assert c.get("/api/pass").json()["unlocked"] is True
    assert c.get("/api/canvases").status_code == 200


def test_pass_redeem_and_consume_send_email_alerts(store, monkeypatch):
    import smtplib
    from automatu.passes import consume_run, create_pass, redeem_pass

    sent: list[object] = []

    class FakeSMTP:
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
            sent.append(msg)

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("AUTOMATU_SMTP_USER", "alerts@example.com")
    monkeypatch.setenv("AUTOMATU_SMTP_PASSWORD", "app-secret-pass")
    monkeypatch.setenv("AUTOMATU_ALERT_EMAIL_TO", "owner@example.com")

    p = create_pass("DeepMind Recruiter", max_runs=3)
    status, tok = redeem_pass(p["code"], async_notify=False)
    assert status["ok"] is True and len(sent) == 1
    assert "Pass redeemed: DeepMind Recruiter (0/3 runs)" in sent[0]["Subject"]
    assert sent[0]["To"] == "owner@example.com"

    after = consume_run(tok, "How does citation checking work?", "built", async_notify=False)
    assert after["remaining"] == 2 and len(sent) == 2
    assert "Live query run: DeepMind Recruiter (1/3 runs)" in sent[1]["Subject"]
    assert "How does citation checking work?" in sent[1].get_content()


def test_cli_pass_create_list_and_revoke(store, capsys):
    from automatu.cli import main

    assert main(["pass", "create", "--label", "CLI Recruiter", "--runs", "4"]) == 0
    out = capsys.readouterr().out
    assert "demo pass for CLI Recruiter:" in out and "4 runs" in out

    assert main(["pass", "list"]) == 0
    listed = capsys.readouterr().out
    assert "CLI Recruiter" in listed and "0/4 runs" in listed
    hint = next(tok for tok in listed.split() if tok.startswith("AU-") and tok.endswith("-****"))

    assert main(["pass", "revoke", hint]) == 0
    rev = capsys.readouterr().out
    assert f"revoked {hint}" in rev


def test_per_pass_hours_override_keeps_2h_pass_active_after_1h_pass_expires(store, capsys):
    from automatu.cli import main
    from automatu.passes import (
        check_mcp_pass,
        consume_agent_run,
        consume_run,
        create_pass,
        list_passes,
        pass_status,
        redeem_pass,
        reserve_mcp_call,
    )

    p1 = create_pass("Default 1h Pass", max_runs=3)
    p2 = create_pass(
        "Double 2h Pass",
        max_runs=6,
        max_agent_runs=6,
        max_mcp_calls=10,
        max_mcp_chars=12000,
        hours=2,
    )
    assert p1["ttl_hours"] == 1 and p1["ttl_seconds"] == 3600
    assert p2["ttl_hours"] == 2 and p2["ttl_seconds"] == 7200

    _, tok1 = redeem_pass(p1["code"], async_notify=False)
    _, tok2 = redeem_pass(p2["code"], async_notify=False)

    # At 90 minutes: 1h pass is expired, while 2h pass remains unlocked across browser, Ask, Hex Agent, and MCP.
    store.db().execute("UPDATE demo_pass SET first_used_at = now() - interval '90 minutes'")
    st1 = pass_status(tok1, cloud=True)
    st2 = pass_status(tok2, cloud=True)
    assert st1["unlocked"] is False and st1["expired"] is True and st1["ttl_hours"] == 1
    assert st2["unlocked"] is True and st2["active"] is True and st2["ttl_hours"] == 2

    with pytest.raises(ValueError, match="1-hour session has ended"):
        consume_run(tok1, "Q?", async_notify=False)
    assert consume_run(tok2, "Q?", async_notify=False)["remaining"] == 5
    assert consume_agent_run(tok2, "AutomatU", "How?", async_notify=False)["agent_remaining"] == 5
    assert check_mcp_pass(p2["code"])["ttl_hours"] == 2
    mcp_st, cap = reserve_mcp_call(p2["code"], "canvases")
    assert mcp_st["mcp_calls_remaining"] == 9 and cap == 1500

    # At 125 minutes: 2h pass also expires with a 2-hour message.
    store.db().execute("UPDATE demo_pass SET first_used_at = now() - interval '125 minutes'")
    st2_exp = pass_status(tok2, cloud=True)
    assert st2_exp["unlocked"] is False and st2_exp["expired"] is True and st2_exp["ttl_hours"] == 2
    with pytest.raises(ValueError, match="2-hour session has ended"):
        consume_run(tok2, "Late?", async_notify=False)
    with pytest.raises(ValueError, match="2-hour session has ended"):
        check_mcp_pass(p2["code"])

    # CLI --hours flag works cleanly
    assert main([
        "pass", "create", "--label", "CLI 2h",
        "--runs", "6", "--agent-runs", "6", "--mcp-calls", "10", "--mcp-chars", "12000", "--hours", "2",
    ]) == 0
    out = capsys.readouterr().out
    assert "6 runs, 6 agent, 10 mcp/12000 chars, 2h" in out
    by_label = {r["label"]: r for r in list_passes()}
    assert by_label["CLI 2h"]["ttl_hours"] == 2
