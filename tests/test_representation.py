"""Tests for server-side representation skeleton mode and 1-hour pass unlock
(box 36, t-ffe932fcde, t-d7ad38cf69, t-1bd1f3c16e)."""
from __future__ import annotations

import json


SECRETS = [
    "SECRET_TOTEM_HEADER_991",
    "SECRET_SUBTOTEM_TEXT_992",
    "SECRET_NOTE_TITLE_993",
    "SECRET_BOX_CONTENT_994",
    "SECRET_REL_WHY_995",
    "SECRET_REL_DISAGREE_996",
    "SECRET_PLAN_WORDS_997",
    "secret_engine.py",
    "compute_secret_rank",
    "secretscope",
    "SECRET_COMMIT_MESSAGE_998",
    "t-9999999999",
    "SECRET_THOUGHT_BODY_999",
    "SECRET_NET_THOUGHT_1001",
    "SECRET_NET_COMMIT_1002",
    "SECRET_TL_COMMIT_1003",
    "SECRET_TL_THOUGHT_1004",
    "SECRET_PHASE_NOTE_1005",
    "SECRET_DRIFT_SUBJECT_1006",
    "secret-builder-name",
    "SECRET_PLAN_AT_WORDS_1007",
    "SECRET_NOTICE_SUBJ_1008",
    "SECRET_CLOSED_NOTE_1009",
    "secret-agent-owner",
    "SECRET_AGENT_NOTE_1010",
]


def _rich_showcase() -> dict:
    sec1 = "Plan Totem (totem) > 1. Sources"
    sec2 = "Plan Totem (totem) > Cloud Sub (sub-totem) > 2. Alignment"
    rid1 = "automatu/secret_engine.py::def compute_secret_rank()"
    rid2 = "automatu/secret_engine.py::def helper_secret()"
    sha1 = "a1b2c3d4e5f6"
    sha2 = "b2c3d4e5f6a1"
    return {
        "version": 1,
        "made_at": "2026-11-26T10:00:00+00:00",
        "canvases": ["AutomatU"],
        "repos": [{"name": "Project AutomatU", "head": sha1, "map": 12}],
        "problems": ["SECRET_PROBLEM_TEXT"],
        "answers": {
            "repos": {
                "repos": [{"repo": "Project AutomatU", "canvas": "AutomatU", "totem": "Plan Totem", "id": 12, "head": sha1, "regions": 2, "placed": 2}]
            },
            "canvases": {
                "canvases": [
                    {
                        "name": "AutomatU",
                        "agent": True,
                        "repos": [{"repo": "Project AutomatU", "name": "Project AutomatU", "totem": "Plan Totem"}],
                        "totems": [
                            {
                                "id": "tm-plan1",
                                "name": "Plan Totem",
                                "owner": "secret-agent-owner",
                                "text": "SECRET_TOTEM_HEADER_991",
                                "items": [{"type": "note", "label": "Note", "name": "SECRET_NOTE_TITLE_993", "text": "SECRET_BOX_CONTENT_994"}],
                                "boxes": [
                                    {
                                        "name": "1. Sources",
                                        "items": [{"type": "note", "label": "Note", "name": "SECRET_NOTE_TITLE_993", "text": "SECRET_BOX_CONTENT_994"}],
                                        "boxes": [],
                                    }
                                ],
                                "subs": [
                                    {
                                        "name": "Cloud Sub",
                                        "text": "SECRET_SUBTOTEM_TEXT_992",
                                        "items": [],
                                        "boxes": [
                                            {
                                                "name": "2. Alignment",
                                                "items": [{"type": "note", "label": "Note", "name": "Inner secret", "text": "SECRET_BOX_CONTENT_994"}],
                                                "boxes": [],
                                            }
                                        ],
                                    }
                                ],
                                # Note-targeted link: must rewrite to "1. Sources" -> "2. Alignment" so board wires still connect.
                                "links": [["SECRET_NOTE_TITLE_993", "2. Alignment"]],
                            }
                        ],
                    }
                ]
            },
            "relations|AutomatU": {
                "canvas": "AutomatU",
                "meaning": True,
                "note": "",
                "numbers": {"mean": 0.4, "sd": 0.1, "bar_in": 0.5, "bar_out": 0.6},
                "boxes": {sec1: {"owner": "Plan Totem (totem)", "code": 1}, sec2: {"owner": "Plan Totem (totem) > Cloud Sub (sub-totem)", "code": 1}},
                "edges": [{"a": sec1, "b": sec2, "w": 2.5, "by": "code", "cross": True, "why": ["SECRET_REL_WHY_995"], "disagree": "SECRET_REL_DISAGREE_996"}],
                "apart": [],
            },
            "code|Project AutomatU": {
                "run": {"id": 12, "repo": "Project AutomatU", "canvas": "AutomatU", "totem": "Plan Totem", "head": sha1, "made_at": "2026-11-26T10:00:00Z", "sections": [sec1, sec2]},
                "words": {sec1: "1. Sources\nSECRET_PLAN_WORDS_997", sec2: "2. Alignment\nSECRET_PLAN_WORDS_997"},
                "places": [
                    {"region": rid1, "section": sec1, "sections": [sec1, sec2], "best": sec1, "near": [sec1], "score": 0.82},
                    {"region": rid2, "section": None, "sections": [], "best": sec2, "near": [sec2], "score": 0.41},
                ],
                "regions": {
                    rid1: {"file": "automatu/secret_engine.py", "name": "def compute_secret_rank()", "lines": [10, 45], "commits": [sha1], "thoughts": ["t-9999999999"], "cites": 1},
                    rid2: {"file": "automatu/secret_engine.py", "name": "def helper_secret()", "lines": [48, 70], "commits": [sha2], "thoughts": [], "cites": 0},
                },
                "commits": {
                    sha1: ["2026-11-25", "feat(secretscope): SECRET_COMMIT_MESSAGE_998"],
                    sha2: ["2026-11-24", "SECRET_COMMIT_MESSAGE_998 without scope"],
                },
                "thoughts": {"t-9999999999": "SECRET_THOUGHT_BODY_999"},
                "gone": 0,
            },
            "code-at|Project AutomatU|9": {
                "run": {"id": 9, "repo": "Project AutomatU", "canvas": "AutomatU", "totem": "Plan Totem", "head": sha2, "made_at": "2026-11-24T10:00:00Z", "sections": [sec1]},
                "words": {sec1: "1. Sources\nSECRET_PLAN_WORDS_997"},
                "places": [{"region": rid1, "section": sec1, "sections": [sec1], "best": sec1, "near": [sec1], "score": 0.80}],
                "regions_gone": {"automatu/secret_engine.py::def old_secret()": {"file": "automatu/secret_engine.py", "name": "def old_secret()", "lines": [0, 0], "commits": [], "thoughts": [], "cites": 0, "gone": True}},
                "gone": 1,
            },
            f"region-thoughts|Project AutomatU|{rid1}": {
                "region": {"id": rid1, "file": "automatu/secret_engine.py", "name": "def compute_secret_rank()", "lines": [10, 45]},
                "commits": [{"sha": sha1[:7], "date": "2026-11-25", "subject": "SECRET_NET_COMMIT_1002"}],
                "order": ["t-9999999999"],
                "thoughts": {
                    "t-9999999999": {
                        "kind": "decision",
                        "outcome": "accepted",
                        "graph": "thought",
                        "text": "SECRET_NET_THOUGHT_1001",
                        "current": True,
                        "role": "cited",
                        "recorded": sha1[:7],
                        "recorded_on": ["2026-11-25", "SECRET_NET_COMMIT_1002"],
                        "settled": sha1[:7],
                        "settled_in": ["2026-11-25", "SECRET_NET_COMMIT_1002"],
                        "links": [],
                    }
                },
                "edges": [{"a": "#", "b": "t-9999999999", "kind": "cites"}],
            },
            "timeline|Project AutomatU": {
                "repo": "Project AutomatU",
                "canvas": "AutomatU",
                "now": "2026-11-26T10:00:00Z",
                "phases": [
                    {
                        "canvas": "AutomatU",
                        "totem": "Plan Totem",
                        "start": "2026-11-20T00:00:00Z",
                        "end": None,
                        "rebuilt": False,
                        "note": "SECRET_PHASE_NOTE_1005",
                        "versions": ["2026-11-24T10:00:00Z"],
                        "commits": 1,
                        "thoughts": 1,
                        "settled": 1,
                        "maps": 2,
                    }
                ],
                "commits": [{"sha": sha1[:7], "at": "2026-11-25T10:00:00Z", "subject": "SECRET_TL_COMMIT_1003"}],
                "thoughts": [{"id": "t-9999999999", "at": "2026-11-25T10:00:00Z", "kind": "decision", "outcome": "accepted", "settled": sha1[:7], "text": "SECRET_TL_THOUGHT_1004"}],
                "maps": [{"id": 9, "at": "2026-11-24T10:00:00Z", "head": sha2[:7], "placed": 1, "regions": 1}, {"id": 12, "at": "2026-11-26T10:00:00Z", "head": sha1[:7], "placed": 1, "regions": 2}],
                "drift": [
                    {
                        "id": 1,
                        "box": sec1,
                        "behind": 1,
                        "progress": 0,
                        "commits": [
                            {
                                "sha": sha1,
                                "at": "2026-11-25T10:00:00Z",
                                "subject": "SECRET_DRIFT_SUBJECT_1006",
                                "state": "behind",
                                "ticked_by": None,
                                "regions": [{"id": rid1, "file": "automatu/secret_engine.py", "name": "def compute_secret_rank()", "start": 10, "end": 45}],
                            }
                        ],
                    }
                ],
            },
            "plan-at|Project AutomatU|2026-11-24T10:00:00Z": {
                "when": "2026-11-24T10:00:00Z",
                "phase": {"canvas": "AutomatU", "totem": "Plan Totem", "start": "2026-11-20T00:00:00Z", "end": None, "rebuilt": False, "note": "SECRET_PHASE_NOTE_1005"},
                "written": "2026-11-24T10:00:00Z",
                "by": "secret-builder-name",
                "boxes": [{"address": sec1, "name": "1. Sources", "words": "1. Sources\nSECRET_PLAN_AT_WORDS_1007"}],
                "changed": {"at": "2026-11-24T10:00:00Z", "added": [sec1], "removed": [], "renamed": [], "reworded": []},
            },
            "notices": {
                "count": 1,
                "behind": [
                    {
                        "id": 1,
                        "repo": "Project AutomatU",
                        "name": "Project AutomatU",
                        "box": sec1,
                        "status": "open",
                        "opened_at": "2026-11-25T10:00:00Z",
                        "updated_at": "2026-11-25T10:00:00Z",
                        "commits": [
                            {
                                "sha": sha1,
                                "at": "2026-11-25T10:00:00Z",
                                "subject": "SECRET_NOTICE_SUBJ_1008",
                                "state": "behind",
                                "ticked_by": None,
                                "regions": [{"id": rid1, "file": "automatu/secret_engine.py", "name": "def compute_secret_rank()", "start": 10, "end": 45}],
                            }
                        ],
                        "closed_at": None,
                        "closed_by": None,
                        "closed_how": None,
                        "closed_note": "",
                        "behind": 1,
                        "progress": 0,
                    }
                ],
                "progress": [],
                "closed": [
                    {
                        "id": 2,
                        "repo": "Project AutomatU",
                        "name": "Project AutomatU",
                        "box": sec2,
                        "status": "closed",
                        "opened_at": "2026-11-24T10:00:00Z",
                        "updated_at": "2026-11-24T11:00:00Z",
                        "commits": [],
                        "closed_at": "2026-11-24T11:00:00Z",
                        "closed_by": "secret-agent-owner",
                        "closed_how": "done",
                        "closed_note": "SECRET_CLOSED_NOTE_1009",
                        "behind": 0,
                        "progress": 0,
                    }
                ],
            },
            "agents": {
                "agents": [
                    {
                        "agent": "secret-agent-owner",
                        "repos": [{"repo": "Project AutomatU", "name": "Project AutomatU", "since": "2026-11-20T00:00:00Z", "note": "SECRET_AGENT_NOTE_1010", "behind": 1, "progress": 0}],
                    }
                ]
            },
        },
    }


def _assert_no_secrets(payload_text: str, where: str) -> None:
    for s in SECRETS:
        assert s not in payload_text, f"leaked {s!r} in {where}"


def test_representation_mode_hides_every_inner_record_and_1h_pass_unlocks_and_expires(store, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from automatu.passes import create_pass
    from automatu.serve import app
    from automatu.showcase import ingest

    f = tmp_path / "rich.json"
    f.write_text(json.dumps(_rich_showcase()), encoding="utf-8")
    ingest(str(f))

    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.a.run.app")
    monkeypatch.setenv("AUTOMATU_PASS_TTL_HOURS", "1")

    c = TestClient(app)

    # 1. Every cloud read route returns representation skeleton data with ZERO secret substrings.
    endpoints = [
        ("/api/showcase", {}),
        ("/api/repos", {}),
        ("/api/canvases", {}),
        ("/api/relations", {"canvas": "AutomatU"}),
        ("/api/code", {"repo": "Project AutomatU"}),
        ("/api/code", {"repo": "Project AutomatU", "run": 9}),
        ("/api/map", {"repo": "Project AutomatU"}),
        ("/api/timeline", {"repo": "Project AutomatU"}),
        ("/api/plan-at", {"repo": "Project AutomatU", "when": "2026-11-24T10:00:00Z"}),
        ("/api/notices", {}),
        ("/api/agents", {}),
        ("/api/desks", {}),
        ("/api/kd", {}),
        ("/api/kd/flows", {"desk": "example-desk"}),
        ("/api/kd/monitoring", {}),
    ]
    for path, params in endpoints:
        res = c.get(path, params=params)
        assert res.status_code == 200, (path, res.text)
        _assert_no_secrets(res.text, path)

    # Outer titles and link structure stay intact on Main/Canvas.
    cv = c.get("/api/canvases").json()["canvases"][0]
    assert cv["name"] == "AutomatU"
    totem = cv["totems"][0]
    assert totem["name"] == "Plan Totem"
    assert totem["boxes"][0]["name"] == "1. Sources"
    assert totem["subs"][0]["name"] == "Cloud Sub"
    assert totem["subs"][0]["boxes"][0]["name"] == "2. Alignment"
    assert totem["links"] == [["1. Sources", "2. Alignment"]], "note-targeted link rewritten to owning box"

    # Code skeleton preserves exact region count, Venn overlap, and commit-scope vs file sub-clusters.
    rep_code = c.get("/api/code", params={"repo": "Project AutomatU"}).json()
    assert len(rep_code["places"]) == 2
    assert len(rep_code["places"][0]["sections"]) == 2, "Venn shared region preserved"
    rep_rids = sorted(rep_code["regions"].keys())
    assert rep_rids == ["src/module_01.py::def region_001()", "src/module_01.py::def region_002()"]

    # Probing a real region id returns 404; clicking a representation hex opens the representation thought graph.
    assert c.get("/api/region-thoughts", params={"repo": "Project AutomatU", "region": "automatu/secret_engine.py::def compute_secret_rank()"}).status_code == 404
    net = c.get("/api/region-thoughts", params={"repo": "Project AutomatU", "region": rep_rids[0]}).json()
    _assert_no_secrets(json.dumps(net), "/api/region-thoughts")
    assert len(net["order"]) == 5 and any(e["kind"] == "cites" for e in net["edges"])

    # 2. Redeeming Pass #1 unlocks all real showcase records for 1 hour.
    p1 = create_pass("Recruiter Pass 1 of 2", max_runs=1)
    red1 = c.post("/api/pass/redeem", json={"code": p1["code"]}, headers={"Origin": "https://automatu-demo.a.run.app"}).json()
    assert red1["ok"] is True and red1["unlocked"] is True and red1["active"] is True

    assert "SECRET_BOX_CONTENT_994" in c.get("/api/canvases").text
    assert "compute_secret_rank" in c.get("/api/code", params={"repo": "Project AutomatU"}).text
    assert "SECRET_NET_THOUGHT_1001" in c.get(
        "/api/region-thoughts",
        params={"repo": "Project AutomatU", "region": "automatu/secret_engine.py::def compute_secret_rank()"},
    ).text

    # 3. After the 1-hour session window elapses, unlocked flips to False and routes revert to Representation Mode.
    store.db().execute("UPDATE demo_pass SET first_used_at = now() - interval '61 minutes'")
    st = c.get("/api/pass").json()
    assert st["unlocked"] is False and st["active"] is False and st["expired"] is True
    _assert_no_secrets(c.get("/api/canvases").text, "/api/canvases after 1h expiry")
    _assert_no_secrets(c.get("/api/code", params={"repo": "Project AutomatU"}).text, "/api/code after 1h expiry")

    # 4. Redeeming Pass #2 (the recruiter's second pass code) unlocks a fresh 1-hour window.
    p2 = create_pass("Recruiter Pass 2 of 2", max_runs=3)
    red2 = c.post("/api/pass/redeem", json={"code": p2["code"]}, headers={"Origin": "https://automatu-demo.a.run.app"}).json()
    assert red2["ok"] is True and red2["unlocked"] is True and red2["remaining"] == 3
    assert "SECRET_BOX_CONTENT_994" in c.get("/api/canvases").text
