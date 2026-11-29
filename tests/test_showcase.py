"""The cloud showcase (t-0e91824235): the page's answers worked out on the user's
PC, scrubbed, loaded into the store and served in cloud mode; and the
migrations an installed AutomatU carries (t-54b1adc9b9). Made-up canvases,
repositories and answers only."""
import json
import tomllib
from pathlib import Path

import pytest


# ------------------------------------------------------------- migrations

def test_the_migrations_are_part_of_the_package():
    from automatu import store
    root = Path(store.__file__).resolve().parent
    assert store.MIGRATIONS == root / "migrations"
    assert (root / "migrations" / "001-store.sql").exists()
    assert (root / "migrations" / "015-showcase.sql").exists()
    data = tomllib.loads((root.parent / "pyproject.toml").read_text(encoding="utf8"))
    assert "migrations/*.sql" in data["tool"]["setuptools"]["package-data"]["automatu"]


def test_migrate_refuses_to_start_with_no_migrations(store, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "MIGRATIONS", tmp_path)
    with pytest.raises(RuntimeError, match="migrations are missing"):
        store.migrate()


# ------------------------------------------------------------- the privacy rules

def test_the_scrub_names_repositories_and_hides_paths_emails_and_phones():
    from automatu.showcase import PATH_MARK, Scrubber, privacy_problems
    s = Scrubber({"E:/Work/Project R": "Project R"})
    got = s({
        "repo": "E:/Work/Project R",
        "said": r"see e:\work\project r\app.py and E:\Work\Other\x.py, kept in C:\Users\me\data",
        "who": "me@example.com, +91 98765 43210, 9876543210",
        "pass": "code " + "AU-" + "7F4K" + "-" + "9M2P and hint AU-7F4K-****",
        "ids": ["t-0123456789", "a1b2c3d4e5f6"],
    })
    assert got["repo"] == "Project R"
    assert got["said"] == f"see Project R\\app.py and Other\\x.py, kept in {PATH_MARK}"
    assert got["who"] == "[email], [phone], [phone]"
    assert got["pass"] == "code AU-XXXX-XXXX and hint AU-7F4K-****"
    assert got["ids"] == ["t-0123456789", "a1b2c3d4e5f6"], "a thought id of ten digits is not a phone number"
    assert privacy_problems({"canvases": ["Plan"], "answers": {"x": got}}) == []


def test_private_data_and_refused_canvases_are_problems():
    from automatu.showcase import privacy_problems
    p = privacy_problems({"canvases": ["Plan", "Resume"], "answers": {
        "canvases": {"canvases": [{"name": "Plan", "words": "write to me@example.com"}]},
        "relations|Ruling Test": {}, "code|R": {"file": "E:\\ter-manager\\x"}}})
    assert any("'Resume'" in x for x in p)
    assert any("email" in x for x in p) and any("private local path" in x for x in p)
    assert any("refused canvas" in x for x in p)
    assert privacy_problems({"canvases": [], "answers": {}}) == ["a showcase needs at least one canvas"]


def test_export_refuses_the_resume_and_canvases_not_in_automatu(monkeypatch):
    import automatu.canvases as canvases
    from automatu.showcase import build
    monkeypatch.setattr(canvases, "added", lambda: ["Plan", "Resume"])
    with pytest.raises(ValueError, match="cannot go in a public showcase"):
        build(["Plan", "Resume"])
    with pytest.raises(ValueError, match="not canvases in AutomatU: Elsewhere"):
        build(["Elsewhere"])


def test_export_gathers_the_pages_answers_and_scrubs_them(monkeypatch):
    import automatu.binding as binding
    import automatu.canvases as canvases
    import automatu.maps as maps
    import automatu.notices as notices
    import automatu.relations as relations
    import automatu.thoughtnet as thoughtnet
    import automatu.timeline as timeline
    import automatu.views as views
    from automatu.showcase import build
    folder = "E:/Work/Project R"
    monkeypatch.setattr(canvases, "added", lambda: ["Plan", "Other"])
    monkeypatch.setattr(binding, "all_bindings", lambda: [{"repo": folder, "canvas": "Plan", "totem": "P"},
                                                          {"repo": "E:/Work/S", "canvas": "Other", "totem": None}])
    monkeypatch.setattr(maps, "mapped_repos", lambda: [{"repo": folder, "canvas": "Plan", "id": 7, "head": "abc", "regions": 2, "placed": 1},
                                                       {"repo": "E:/Work/S", "canvas": "Other", "id": 8, "head": "def", "regions": 1, "placed": 1}])
    monkeypatch.setattr(views, "canvases_view", lambda: {"canvases": [
        {"name": "Plan", "agent": True, "repos": [{"repo": folder, "name": "Project R", "totem": "P"}],
         "totems": [{"name": "P", "items": [{"type": "file", "src": "/api/canvas-image?x", "label": "Image"}], "boxes": [], "subs": []}]},
        {"name": "Other", "agent": False, "repos": [], "totems": []}]})
    monkeypatch.setattr(views, "code_view", lambda repo, run=None: {"run": {"id": 7, "repo": repo}, "regions": {"a.py::f": {}, "a.py::g": {}}})
    monkeypatch.setattr(views, "_repo", lambda repo: object())
    monkeypatch.setattr(thoughtnet, "region_net", lambda repo, rid: {"region": {"id": rid}, "thoughts": {}})
    monkeypatch.setattr(relations, "relations", lambda c: {"canvas": c, "said": "built in " + folder})
    monkeypatch.setattr(timeline, "timeline", lambda repo: (_ for _ in ()).throw(RuntimeError("no history")))
    monkeypatch.setattr(notices, "notices", lambda repo: {"count": 0, "behind": [], "progress": [], "closed": []})
    monkeypatch.setattr(notices, "agents", lambda: [])

    snap = build(["Plan"])
    a = snap["answers"]
    assert snap["canvases"] == ["Plan"] and snap["repos"] == [{"name": "Project R", "head": "abc", "map": 7}]
    assert [c["name"] for c in a["canvases"]["canvases"]] == ["Plan"], "only the chosen canvases"
    assert "src" not in a["canvases"]["canvases"][0]["totems"][0]["items"][0], "images stay on the PC"
    assert a["repos"]["repos"][0]["repo"] == "Project R", "a folder becomes the repository's name"
    assert a["code|Project R"]["run"]["repo"] == "Project R"
    assert set(k for k in a if k.startswith("region-thoughts|")) == {"region-thoughts|Project R|a.py::f", "region-thoughts|Project R|a.py::g"}
    assert a["relations|Plan"]["said"] == "built in Project R"
    assert "relations|Other" not in a and not any("Work/S" in k for k in a)
    assert snap["problems"] == ["timeline of Project R: no history"]
    assert "E:/" not in json.dumps(snap)


def test_an_earlier_map_is_kept_as_its_own_part_and_put_back_together():
    from automatu.showcase import past_part, past_view
    newest = {"run": {"id": 9}, "words": {"A": "now"}, "places": [{"region": "a.py::f"}], "gone": 0,
              "regions": {"a.py::f": {"file": "a.py"}}, "commits": {"c1": ["2026-11-20", "x"]}, "thoughts": {"t-1": "y"}}
    earlier = {"run": {"id": 4}, "words": {"A": "then"}, "places": [{"region": "old.py::g"}], "gone": 1,
               "regions": {"a.py::f": {"file": "a.py"}, "old.py::g": {"file": "old.py", "gone": True}},
               "commits": newest["commits"], "thoughts": newest["thoughts"]}
    part = past_part(earlier)
    assert set(part) == {"run", "words", "places", "gone", "regions_gone"}, "HEAD's regions, commits and thoughts are not kept twice"
    assert past_view(part, newest) == earlier


# ------------------------------------------------------------- ingest and serve

def _snapshot(**answers):
    return {"version": 1, "made_at": "2026-11-22T10:00:00+00:00", "canvases": ["Plan"],
            "repos": [{"name": "Project R", "head": "abc", "map": 7}], "problems": [], "answers": answers}


def test_ingest_loads_a_showcase_and_cloud_mode_serves_it(store, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from automatu.serve import app
    from automatu.showcase import ingest
    f = tmp_path / "showcase.json"
    f.write_text(json.dumps(_snapshot(**{
        "repos": {"repos": [{"repo": "Project R", "canvas": "Plan", "id": 7}]},
        "canvases": {"canvases": [{"name": "Plan", "agent": True, "totems": [], "repos": []}]},
        "relations|Plan": {"canvas": "Plan", "pairs": []},
        "code|Project R": {"run": {"id": 7, "repo": "Project R"}, "regions": {"a.py::f": {"file": "a.py"}}, "commits": {}, "thoughts": {}},
        "code-at|Project R|5": {"run": {"id": 5, "repo": "Project R"}, "words": {}, "regions_gone": {"old.py::g": {"gone": True}}},
        "timeline|Project R": {"repo": "Project R"},
        "plan-at|Project R|2026-11-09T01:39:00.000Z": {"when": "2026-11-09T01:39:00.000Z", "sections": []},
        "region-thoughts|Project R|a.py::f": {"region": {"id": "a.py::f"}},
        "notices": {"count": 1, "behind": [], "progress": [], "closed": []},
        "agents": {"agents": []}})), encoding="utf-8")
    assert ingest(str(f))["answers"] == 10

    c = TestClient(app)
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-demo.a.run.app")

    # Without a pass code, cloud mode serves the representation skeleton (outer titles kept, real region ids hidden).
    assert c.get("/api/showcase").json()["representation"] is True
    assert c.get("/api/showcase").json()["canvases"] == ["Plan"]
    assert c.get("/api/repos").json()["repos"][0]["repo"] == "Project R"
    assert c.get("/api/canvases").json()["canvases"][0]["name"] == "Plan"
    assert c.get("/api/relations", params={"canvas": "Plan"}).json()["canvas"] == "Plan"
    rep_code = c.get("/api/code", params={"repo": "Project R"}).json()
    assert rep_code["run"]["id"] == 7 and "a.py::f" not in rep_code["regions"]
    rep_rid = next(iter(rep_code["regions"]))
    assert c.get("/api/region-thoughts", params={"repo": "Project R", "region": rep_rid}).status_code == 200
    assert c.get("/api/region-thoughts", params={"repo": "Project R", "region": "a.py::f"}).status_code == 404

    # Redeeming a pass code unlocks the real showcase answers for the 1-hour session window (t-ffe932fcde, t-d7ad38cf69).
    from automatu.passes import create_pass
    p = create_pass("Showcase Reviewer", max_runs=3)
    assert c.post("/api/pass/redeem", json={"code": p["code"]}, headers={"Origin": "https://automatu-demo.a.run.app"}).json()["ok"] is True

    assert c.get("/api/showcase").json()["canvases"] == ["Plan"]
    assert "representation" not in c.get("/api/showcase").json()
    assert c.get("/api/code", params={"repo": "Project R"}).json()["run"]["id"] == 7
    assert c.get("/api/code", params={"repo": "Project R", "run": 7}).status_code == 200
    past = c.get("/api/code", params={"repo": "Project R", "run": 5}).json()
    assert past["run"]["id"] == 5 and set(past["regions"]) == {"a.py::f", "old.py::g"}, "an earlier map, for the timeline's replay"
    assert c.get("/api/map", params={"repo": "Project R"}).status_code == 200
    assert c.get("/api/timeline", params={"repo": "Project R"}).json()["repo"] == "Project R"
    assert c.get("/api/plan-at", params={"repo": "Project R", "when": "2026-11-09T01:39:00.000Z"}).json()["sections"] == []
    assert c.get("/api/region-thoughts", params={"repo": "Project R", "region": "a.py::f"}).status_code == 200
    assert c.get("/api/notices").json()["count"] == 1 and c.get("/api/agents").json() == {"agents": []}

    for path, params, code, says in [
        ("/api/code", {"repo": "Project R", "run": 6}, 404, "map 6 of Project R"),
        ("/api/code", {"repo": "Elsewhere"}, 404, "not in this showcase"),
        ("/api/region-thoughts", {"repo": "Project R", "region": "b.py::g"}, 404, "not in this showcase"),
        ("/api/plan-at", {"repo": "Project R", "when": "2026-11-20T00:00:00Z"}, 404, "only the timeline's plan versions"),
        ("/api/canvas-image", {"canvas": "Plan", "id": "x"}, 404, "File Fabric"),
        ("/api/canvases/available", {}, 403, "read-only"),
        ("/api/bind/repos", {}, 403, "read-only"),
    ]:
        r = c.get(path, params=params)
        assert r.status_code == code and says in r.json()["detail"], (path, r.json())

    monkeypatch.delenv("AUTOMATU_MODE")
    assert c.get("/api/showcase").status_code == 404, "on the PC the maps are live, not a showcase"


def test_ingest_refuses_a_showcase_with_private_data_and_keeps_the_old_one(store, tmp_path):
    from automatu.showcase import answer, ingest
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(_snapshot(repos={"repos": []})), encoding="utf-8")
    ingest(str(good))
    bad.write_text(json.dumps(_snapshot(repos={"repos": [{"repo": "C:\\Users\\me\\R"}]})), encoding="utf-8")
    with pytest.raises(ValueError, match="private local path"):
        ingest(str(bad))
    assert json.loads(answer("repos")) == {"repos": []}
    old = _snapshot(repos={"repos": []})
    old["version"] = 0
    bad.write_text(json.dumps(old), encoding="utf-8")
    with pytest.raises(ValueError, match="export it again"):
        ingest(str(bad))
