"""Cloud Hex Agents (Vertex AI Gemini Flash via adk-desk over A2A) for cloud
showcase mode (t-ae91ac2916).

Pass Code holders can click Agents on any showcased hex, place a read-only
Gemini Flash agent scoped to their 1-hour browser session, and ask up to
max_agent_runs (default 3) high-level how-it-works questions — tracked
separately from Knowledge Desk Ask's max_runs (default 3).

Strict guarantees:
- Unauthenticated callers cannot place or message any agent (zero Vertex AI
  spend, zero Postgres writes).
- Strictly read-only: only the single Vertex AI Gemini Flash model is offered;
  zero shell execution, zero file writes, zero canvas writes, zero access to
  private builder chat groups.
- Every question atomically consumes 1 Hex Agent run and fires an email alert
  before calling adk-desk over A2A 1.0 with AutomatU's Work Desks bearer token.
- Session state is stored in cloud_hex_chat keyed by (session_hash, canvas) so
  it survives Cloud Run scaling/cold starts and stays strictly isolated per
  redeemed pass session.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import re

import httpx

from . import desks
from .passes import COOKIE_NAME, _sha256, consume_agent_run, pass_status
from .showcase import answer as showcase_answer
from .store import db

CLOUD_AGENT = "gemini"
CLOUD_MODEL_ID = "gemini-3-flash-preview"
CLOUD_MODEL_NAME = "Gemini Flash (Vertex AI)"
CLOUD_FOLDER = "Cloud Showcase (read-only · Vertex AI Gemini Flash)"
CLOUD_MODELS = {
    CLOUD_AGENT: [{"id": CLOUD_MODEL_ID, "name": CLOUD_MODEL_NAME}],
}
ADK_TIMEOUT = 60.0
HTTP_TRANSPORT = None   # tests plug a mock httpx.AsyncBaseTransport here
ASYNC_NOTIFY = True     # tests may set False for synchronous SMTP assertions


def adk_url() -> str:
    """Base URL for the Cloud Run ADK specialist desk (Gemini Flash on Vertex AI)."""
    direct = (os.environ.get("AUTOMATU_ADK_DESK") or "").strip().rstrip("/")
    if direct:
        return direct
    for u in desks.desk_urls():
        if "adk-desk" in u.lower():
            return u.rstrip("/")
    return ""


def showcased_canvases() -> list[str]:
    """Canvas names present in the ingested cloud showcase."""
    try:
        meta_raw = showcase_answer("_meta")
        if meta_raw:
            meta = json.loads(meta_raw)
            names = [str(c) for c in (meta.get("canvases") or []) if c]
            if names:
                return names
        cv_raw = showcase_answer("canvases")
        if cv_raw:
            cvs = json.loads(cv_raw).get("canvases") or []
            return [str(c.get("name") or "") for c in cvs if c.get("name")]
    except Exception:
        return []
    return []


def _cloud_desk(canvas: str) -> dict | None:
    names = showcased_canvases()
    if canvas not in names:
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", canvas.lower()).strip("-") or "showcase"
    return {
        "slug": f"cloud-{slug}",
        "name": f"{canvas} (Cloud)",
        "role": (
            f"Read-only Vertex AI Gemini Flash showcase agent for {canvas}. "
            "Explains how the project works at a high level with verified citations from built work."
        ),
        "main_canvas": canvas,
        "attached": [n for n in names if n != canvas],
        "owner": "cloud-gemini-flash",
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_chat(session_token: str, canvas: str) -> dict | None:
    row = db().execute(
        "SELECT agent, model, chosen_at, messages FROM cloud_hex_chat "
        "WHERE session_hash = %s AND canvas = %s",
        (_sha256(session_token), canvas),
    ).fetchone()
    if not row:
        return None
    agent, model, chosen_at, messages = row
    if isinstance(messages, str):
        try:
            messages = json.loads(messages)
        except ValueError:
            messages = []
    return {
        "agent": agent,
        "model": model,
        "chosen_at": chosen_at.isoformat() if chosen_at else "",
        "messages": list(messages or []),
    }


def placed_cards(session_token: str | None) -> list[dict]:
    """Canvases where this unlocked pass session has placed a Cloud Hex Agent."""
    if not session_token:
        return []
    st = pass_status(session_token, cloud=True)
    if not st.get("unlocked"):
        return []
    rows = db().execute(
        "SELECT canvas, agent, model FROM cloud_hex_chat WHERE session_hash = %s ORDER BY chosen_at",
        (_sha256(session_token),),
    ).fetchall()
    out = []
    for canvas, agent, model in rows:
        slug = re.sub(r"[^a-z0-9]+", "-", canvas.lower()).strip("-") or "showcase"
        out.append({
            "slug": f"cloud-{slug}",
            "canvas": canvas,
            "agent": agent,
            "model": model,
            "state": "idle",
        })
    return out


def view(session_token: str | None, canvas: str) -> dict:
    """DeskAgentView-compatible payload for Cloud Hex Agents."""
    st = pass_status(session_token, cloud=True)
    if not st.get("unlocked"):
        return {
            "canvas": canvas,
            "note": (
                "Cloud showcase mode is read-only — enter a Pass Code (from the cover letter or resume) "
                "to deploy a read-only Vertex AI Gemini Flash agent in this hex (3 questions per pass)."
            ),
        }
    desk = _cloud_desk(canvas)
    if desk is None:
        return {"canvas": canvas, "note": f"{canvas} is not part of this cloud showcase."}
    chat = _get_chat(session_token or "", canvas)
    agent_now = None
    messages: list[dict] = []
    if chat:
        agent_now = {
            "agent": chat["agent"],
            "model": chat["model"],
            "folder": CLOUD_FOLDER,
            "chosen_at": chat["chosen_at"],
            "state": "idle",
            "working_on": None,
            "steps": [],
            "said": "",
        }
        messages = chat["messages"]
    return {
        "canvas": canvas,
        "desk": desk,
        "agent": agent_now,
        "messages": messages,
        "models": CLOUD_MODELS,
        "folder": CLOUD_FOLDER,
        "note": "",
        "cloud_pass": {
            "mode": "cloud",
            "label": st.get("label", ""),
            "used_agent_runs": st.get("used_agent_runs", 0),
            "max_agent_runs": st.get("max_agent_runs", 3),
            "agent_remaining": st.get("agent_remaining", 0),
            "remaining": st.get("remaining", 0),
            "max_runs": st.get("max_runs", 3),
        },
    }


def choose(session_token: str | None, canvas: str, agent: str, model: str) -> dict:
    """Places the read-only Vertex AI Gemini Flash agent on a showcased hex for
    this unlocked pass session."""
    st = pass_status(session_token, cloud=True)
    if not st.get("unlocked") or not session_token:
        raise PermissionError(
            "cloud showcase mode is read-only: enter a Pass Code to deploy a Gemini Flash agent"
        )
    if _cloud_desk(canvas) is None:
        raise ValueError(f"{canvas} is not part of this cloud showcase")
    if (agent or "").strip().lower() != CLOUD_AGENT:
        raise PermissionError(
            "cloud showcase mode is read-only: only the Vertex AI Gemini Flash agent may be placed here"
        )
    chosen_model = (model or "").strip() or CLOUD_MODEL_ID
    if chosen_model != CLOUD_MODEL_ID:
        raise ValueError(f"unsupported cloud model {chosen_model!r}; only {CLOUD_MODEL_ID} is available")
    db().execute(
        "INSERT INTO cloud_hex_chat (session_hash, canvas, agent, model, chosen_at, messages, updated_at) "
        "VALUES (%s, %s, %s, %s, now(), '[]'::jsonb, now()) "
        "ON CONFLICT (session_hash, canvas) DO UPDATE "
        "SET agent = EXCLUDED.agent, model = EXCLUDED.model, updated_at = now()",
        (_sha256(session_token), canvas, CLOUD_AGENT, chosen_model),
    )
    return view(session_token, canvas)


def detach(session_token: str | None, canvas: str) -> dict:
    """Detaches the session-scoped Cloud Hex Agent and clears its chat."""
    st = pass_status(session_token, cloud=True)
    if not st.get("unlocked") or not session_token:
        raise PermissionError(
            "cloud showcase mode is read-only: enter a Pass Code to manage a Cloud Hex Agent"
        )
    row = db().execute(
        "DELETE FROM cloud_hex_chat WHERE session_hash = %s AND canvas = %s RETURNING canvas",
        (_sha256(session_token), canvas),
    ).fetchone()
    if not row:
        raise ValueError("no agent is placed at this hex")
    return view(session_token, canvas)


async def ask_adk(
    canvas: str,
    question: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Calls adk-desk (Vertex AI Gemini Flash + citation guardrail) over A2A 1.0."""
    url = adk_url()
    if not url:
        return {"ok": False, "error": "Cloud ADK desk (Vertex AI Gemini Flash) is not configured."}
    token = desks._token()
    if not token:
        return {"ok": False, "error": "Cloud ADK desk token is not configured on this server."}
    prompt = (
        f"Canvas focus: {canvas}. Give a concise, high-level 'how it works' explanation "
        "(4 to 6 sentences) grounded in verified [h:...] citations from built work. "
        "Do not dump low-level code internals — the author explains backend details live. "
        f"Question: {question[:1500]}"
    )
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": os.urandom(8).hex(),
                "role": "ROLE_USER",
                "parts": [{"data": {"skill": "project-qa", "question": prompt, "k": 8}}],
            }
        },
    }
    tr = transport if transport is not None else HTTP_TRANSPORT
    try:
        async with httpx.AsyncClient(timeout=ADK_TIMEOUT, transport=tr) as client:
            r = await client.post(
                url + "/",
                json=body,
                headers={"Authorization": "Bearer " + token, "A2A-Version": "1.0"},
            )
    except httpx.HTTPError:
        return {"ok": False, "error": "Vertex AI Gemini Flash desk did not answer right now — please try again."}
    if r.status_code == 401:
        return {"ok": False, "error": "Cloud ADK desk refused AutomatU's token."}
    if r.status_code >= 400:
        return {"ok": False, "error": f"Cloud ADK desk answered HTTP {r.status_code}."}
    try:
        j = r.json()
    except ValueError:
        return {"ok": False, "error": f"Cloud ADK desk returned non-JSON ({r.status_code})."}
    if j.get("error"):
        err = j["error"]
        return {"ok": False, "error": str(err.get("message") if isinstance(err, dict) else err)}
    res = j.get("result") or {}
    task = res.get("task") or {}
    state = (task.get("status") or {}).get("state")
    if task and state not in (None, "TASK_STATE_COMPLETED"):
        said = " ".join(
            p.get("text", "")
            for p in ((task.get("status") or {}).get("message") or {}).get("parts") or []
        ).strip()
        return {"ok": False, "error": said or "Cloud ADK desk could not finish that question."}
    parts = (
        [p for a in (task.get("artifacts") or []) for p in (a.get("parts") or [])]
        or (res.get("message") or {}).get("parts")
        or []
    )
    data = next((p["data"] for p in parts if isinstance(p.get("data"), dict)), None)
    text_fallback = " ".join(p.get("text", "") for p in parts if isinstance(p.get("text"), str)).strip()
    if data and (data.get("answer") or text_fallback):
        return {
            "ok": True,
            "answer": str(data.get("answer") or text_fallback).strip(),
            "hexes": list(data.get("hexes") or []),
            "tries": int(data.get("tries") or 1),
            "checked": bool(data.get("checked", True)),
            "trace_id": str(data.get("trace_id") or ""),
        }
    if text_fallback:
        return {"ok": True, "answer": text_fallback, "hexes": [], "tries": 1, "checked": False, "trace_id": ""}
    return {"ok": False, "error": "Cloud ADK desk answered with no text."}


async def send(
    session_token: str | None,
    canvas: str,
    text: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Atomically consumes 1 Cloud Hex Agent question, queries adk-desk over
    A2A (Vertex AI Gemini Flash), persists the reply in cloud_hex_chat, and
    returns the updated DeskAgentView."""
    st = pass_status(session_token, cloud=True)
    if not st.get("unlocked") or not session_token:
        raise PermissionError(
            "cloud showcase mode is read-only: enter a Pass Code to ask a Cloud Hex Agent"
        )
    q = (text or "").strip()
    if not q:
        raise ValueError("enter a question for the Gemini Flash agent")
    if _cloud_desk(canvas) is None:
        raise ValueError(f"{canvas} is not part of this cloud showcase")
    chat = _get_chat(session_token, canvas)
    if not chat:
        raise ValueError("place the Gemini Flash agent on this hex first")

    # Enforce separate 3-question cap and fire email alert BEFORE calling Vertex AI.
    consume_agent_run(session_token, canvas, q, async_notify=ASYNC_NOTIFY)

    ans = await ask_adk(canvas, q, transport=transport)
    msgs = list(chat["messages"])
    next_id = max((int(m.get("id") or 0) for m in msgs), default=0) + 1
    now = _now_iso()
    msgs.append({
        "id": next_id,
        "at": now,
        "who": "user",
        "by": "You",
        "kind": "message",
        "text": q,
        "state": "done",
        "data": {},
    })
    if ans.get("ok"):
        hexes = ans.get("hexes") or []
        steps = [
            {"title": "Queried adk-desk (Vertex AI Gemini Flash) over A2A 1.0", "status": "done"},
            {
                "title": (
                    f"Verified {len(hexes)} hex citation{'s' if len(hexes) == 1 else ''} via Knowledge Desk"
                    if ans.get("checked") and hexes
                    else "Completed read-only showcase synthesis"
                ),
                "status": "done",
            },
        ]
        msgs.append({
            "id": next_id + 1,
            "at": _now_iso(),
            "who": "agent",
            "by": CLOUD_MODEL_NAME,
            "kind": "reply",
            "text": ans["answer"],
            "state": "",
            "data": {"steps": steps, "hexes": hexes, "trace_id": ans.get("trace_id", "")},
        })
    else:
        msgs.append({
            "id": next_id + 1,
            "at": _now_iso(),
            "who": "agent",
            "by": CLOUD_MODEL_NAME,
            "kind": "note",
            "text": ans.get("error") or "Gemini Flash could not answer that question.",
            "state": "failed",
            "data": {},
        })

    db().execute(
        "UPDATE cloud_hex_chat SET messages = %s::jsonb, updated_at = now() "
        "WHERE session_hash = %s AND canvas = %s",
        (json.dumps(msgs), _sha256(session_token), canvas),
    )
    return view(session_token, canvas)


__all__ = [
    "CLOUD_AGENT",
    "CLOUD_FOLDER",
    "CLOUD_MODELS",
    "CLOUD_MODEL_ID",
    "CLOUD_MODEL_NAME",
    "COOKIE_NAME",
    "adk_url",
    "ask_adk",
    "choose",
    "detach",
    "placed_cards",
    "send",
    "showcased_canvases",
    "view",
]
