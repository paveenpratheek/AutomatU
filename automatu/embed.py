"""Embeddings, made locally by Ollama (bge-m3, 1024 numbers) and kept in the store
by key and a hash of their text - never the text - so each commit message,
thought and section is embedded once, and again only when its words change
(t-b05ce583a1). Local, so no API key is needed (t-6124ec5728).
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request

import numpy as np

from .store import db

MODEL = os.environ.get("AUTOMATU_EMBED_MODEL", "bge-m3")
# EmbeddingGemma reads a text differently by what it is for, and is told so, as
# its makers ask: here every text - a box's words, a commit, a decision - is
# compared with others for likeness (t-ca3943cad2). bge-m3 takes plain text.
PROMPTS = {"embeddinggemma": "task: sentence similarity | query: "}
PROMPT = next((p for k, p in PROMPTS.items() if MODEL.startswith(k)), "")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
BATCH = 16


def text_hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:32]


def embed_backend() -> str:
    """'ollama' locally (default, zero API keys); 'vertex' on Google Cloud
    over IAM Application Default Credentials (t-a483a4a35c)."""
    b = (os.environ.get("AUTOMATU_EMBED_BACKEND") or "ollama").strip().lower()
    if b not in ("ollama", "vertex"):
        raise ValueError(f"AUTOMATU_EMBED_BACKEND must be 'ollama' or 'vertex' (got {b!r})")
    return b


def embed_model() -> str:
    override = (os.environ.get("AUTOMATU_EMBED_MODEL") or "").strip()
    if override:
        return override
    return "text-embedding-005" if embed_backend() == "vertex" else MODEL


def model_key() -> str:
    """The model name kept in vector_cache so Ollama and Vertex vectors never
    collide on the same text hash (t-a483a4a35c)."""
    m = embed_model()
    return f"vertex:{m}" if embed_backend() == "vertex" else m


def vertex_embed_texts(texts: list[str], *, client=None) -> list[np.ndarray]:
    """Texts to vectors through Vertex AI text-embedding-005 over IAM ADC
    (no API key, t-a483a4a35c)."""
    if not texts:
        return []
    if client is None:
        from google import genai
        project = (os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCP_PROJECT") or "").strip() or None
        location = (os.environ.get("GOOGLE_CLOUD_LOCATION") or "us-central1").strip()
        client = genai.Client(vertexai=True, project=project, location=location)
    model = embed_model()
    out: list[np.ndarray] = []
    for i in range(0, len(texts), 32):
        batch = texts[i:i + 32]
        res = client.models.embed_content(model=model, contents=batch)
        out += [np.asarray(e.values, dtype=np.float32) for e in res.embeddings]
    return out


def embed_texts(texts: list[str], *, vertex_client=None) -> list[np.ndarray]:
    """Texts to vectors, in order, through Ollama (default) or Vertex AI."""
    if embed_backend() == "vertex":
        return vertex_embed_texts(texts, client=vertex_client)
    model = embed_model()
    prompt = next((p for k, p in PROMPTS.items() if model.startswith(k)), "")
    out: list[np.ndarray] = []
    for i in range(0, len(texts), BATCH):
        body = json.dumps({"model": model, "input": [prompt + t for t in texts[i:i + BATCH]], "truncate": True}).encode("utf-8")
        req = urllib.request.Request(OLLAMA + "/api/embed", data=body, headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as res:
                j = json.loads(res.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise RuntimeError("Ollama is not answering at " + OLLAMA + ": start it, with " + model + " pulled") from e
        if not isinstance(j.get("embeddings"), list):
            raise RuntimeError("Ollama could not embed: " + str(j.get("error")))
        out += [np.asarray(v, dtype=np.float32) for v in j["embeddings"]]
    return out


def embed_cached(items: list[tuple[str, str]]) -> tuple[dict[str, np.ndarray], int]:
    """items: (key, text) -> (key -> vector, how many had to be made). Vectors
    are kept by the text they came from, so a box's old and new words never
    push each other out and a text is embedded once, ever; the key only says
    which item a vector answers. An empty text gets no vector."""
    key_model = model_key()
    want = {k: (t, text_hash(t)) for k, t in items if t and t.strip()}
    by_hash = {h: t for t, h in want.values()}
    hashes = list(by_hash)
    found: dict[str, np.ndarray] = {}
    for i in range(0, len(hashes), 1000):
        rows = db().execute("SELECT text_hash, vec FROM vector_cache WHERE model = %s AND text_hash = ANY(%s)", (key_model, hashes[i:i + 1000]))
        for h, vec in rows:
            found[h] = np.asarray(vec.to_numpy() if hasattr(vec, "to_numpy") else vec, dtype=np.float32)
    missing = [h for h in hashes if h not in found]
    if missing:
        vecs = embed_texts([by_hash[h] for h in missing])
        conn = db()
        with conn.transaction():
            for h, v in zip(missing, vecs):
                conn.execute("INSERT INTO vector_cache (model, text_hash, vec) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (key_model, h, v))
                found[h] = v
    return {k: found[h] for k, (_, h) in want.items() if h in found}, len(missing)


def normalise(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n else v


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    d = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / d) if d else 0.0
