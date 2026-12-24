"""Slice 3 tests: AutomatU Google Cloud Run readiness (t-a8834526f7,
t-a483a4a35c, t-d696c597b0, t-0dd4deabe3).

Covers:
1. Vertex AI embedding backend switch (AUTOMATU_EMBED_BACKEND=ollama|vertex)
   and model_key isolation with a fake Vertex client.
2. Direct AUTOMATU_WORKDESKS_TOKEN environment variable for Cloud Run Secret
   Manager injection.
3. GET /healthz readiness probe, AUTOMATU_PUBLIC_URL origin validation behind a
   Cloud Run TLS proxy, and AUTOMATU_MODE=cloud read-only 403 guard on local
   filesystem / ACP mutating routes.
4. pyproject.toml dependency cleanup (unused langgraph removed, gcp extra
   declared).
"""
from __future__ import annotations

import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from automatu import desks, embed, settings
from automatu.serve import app


class _FakeVertexClient:
    def __init__(self):
        self.calls: list[tuple[str, list[str]]] = []
        self.models = self

    def embed_content(self, *, model: str, contents: list[str]):
        self.calls.append((model, list(contents)))
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[float(len(t)), 1.0, 0.5]) for t in contents]
        )


def test_embed_backend_switches_between_ollama_and_vertex(monkeypatch):
    monkeypatch.delenv("AUTOMATU_EMBED_BACKEND", raising=False)
    monkeypatch.delenv("AUTOMATU_EMBED_MODEL", raising=False)
    assert embed.embed_backend() == "ollama"
    assert embed.model_key() == settings.get("model")

    monkeypatch.setenv("AUTOMATU_EMBED_BACKEND", "vertex")
    assert embed.embed_backend() == "vertex"
    assert embed.embed_model() == "text-embedding-005"
    assert embed.model_key() == "vertex:text-embedding-005"

    fake = _FakeVertexClient()
    vecs = embed.embed_texts(["first section", "second commit"], vertex_client=fake)
    assert len(vecs) == 2
    assert isinstance(vecs[0], np.ndarray) and vecs[0].dtype == np.float32
    assert fake.calls == [("text-embedding-005", ["first section", "second commit"])]

    monkeypatch.setenv("AUTOMATU_EMBED_BACKEND", "invalid")
    with pytest.raises(ValueError, match="AUTOMATU_EMBED_BACKEND"):
        embed.embed_backend()


def test_desks_token_reads_direct_env_var_on_cloud_run(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKENS", str(tmp_path / "missing.json"))
    monkeypatch.delenv("AUTOMATU_WORKDESKS_TOKEN", raising=False)
    assert desks._token() is None

    monkeypatch.setenv("AUTOMATU_WORKDESKS_TOKEN", "cloud-secret-token")
    assert desks._token() == "cloud-secret-token"


def test_healthz_and_cloud_mode_read_only_guard_and_public_url_origin(monkeypatch):
    c = TestClient(app)

    monkeypatch.delenv("AUTOMATU_MODE", raising=False)
    r = c.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "automatu", "mode": "local"}

    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    monkeypatch.setenv("AUTOMATU_PUBLIC_URL", "https://automatu-web.a.run.app/")
    assert c.get("/healthz").json()["mode"] == "cloud"

    # In cloud mode, desk-agents view returns a read-only note without touching Postgres or agy
    da = c.get("/api/desk-agents", params={"canvas": "AutomatU"}).json()
    assert da["canvas"] == "AutomatU" and "read-only" in da["note"].lower()

    # Cloud Run public origin is accepted by _own_page, and then _local_only blocks local mutations with 403
    pub_headers = {"origin": "https://automatu-web.a.run.app"}
    for path, body in [
        ("/api/canvases/add", {"canvas": "Portfolio"}),
        ("/api/canvases/remove", {"canvas": "Portfolio"}),
        ("/api/bind", {"repo": "E:/x/R", "canvas": "C"}),
        ("/api/desk-agents/choose", {"canvas": "AutomatU", "agent": "agy", "model": "m", "folder": "E:/x"}),
    ]:
        res = c.post(path, json=body, headers=pub_headers)
        assert res.status_code == 403
        assert "cloud showcase mode is read-only" in res.json()["detail"]

    # An untrusted origin is still rejected by _own_page before anything else
    evil = c.post("/api/canvases/add", json={"canvas": "Portfolio"}, headers={"origin": "https://evil.example"})
    assert evil.status_code == 403
    assert "only AutomatU's own page" in evil.json()["detail"]


def test_pyproject_drops_unused_langgraph_and_declares_gcp_extra():
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf8"))
    deps = " ".join(data["project"]["dependencies"])
    assert "langgraph" not in deps
    gcp_deps = " ".join(data["project"]["optional-dependencies"]["gcp"])
    assert "google-genai" in gcp_deps and "opentelemetry-sdk" in gcp_deps
