"""Chat groups, seen and steered (box 41; t-44e5ed07b1 in Project WorkDesk).

The builders' chat groups are Work Desks': their rules and their store are its
group module over its own database (t-718bbf9a94 in Project WorkDesk). This is
the user's way in. AutomatU shows every group - its members and its motives,
open first, each with its messages - and passes on what the user does: making
a group and naming its members, posting as User, and closing a motive with
what was concluded. It keeps none of it.

Locally (default) AutomatU calls Work Desks' group module directly. When
AUTOMATU_GROUPS_URL is set on this PC, it forwards those same calls over HTTPS
to Work Desks' owner-gated /groups/* routes with the automatu Bearer token,
avoiding cloud-sql-proxy while keeping public Cloud Run automatu-web free of
groups (t-bcab277822).

Every change is taken only from AutomatU's own page (serve.py). Nothing an
agent says in a group is taken as the user's yes (t-098d32cbda in Project
WorkDesk).
"""
from __future__ import annotations

import importlib.util
import os

import httpx

USER = "User"
TIMEOUT = 10.0
HTTP_TRANSPORT = None   # tests plug a mock httpx transport here


def cloud_url() -> str:
    """Optional Work Desks Cloud Run base URL for steering cloud chat groups (t-bcab277822)."""
    return (os.environ.get("AUTOMATU_GROUPS_URL") or "").strip().rstrip("/")


def missing() -> str:
    """Empty when cloud groups URL is set or Work Desks is installed beside AutomatU; else what to do."""
    if cloud_url():
        return ""
    if importlib.util.find_spec("workdesks") is None:
        return ("Chat groups are kept by Work Desks: install it beside AutomatU with "
                r'.venv\Scripts\pip install -e "<Project WorkDesk folder>", then start AutomatU again.')
    return ""


def _store():
    from workdesks.config import db_url
    from workdesks.groups import Groups
    return Groups(db_url())


def _http(method: str, path: str, body: dict | None = None) -> dict:
    from . import desks
    url = cloud_url()
    tok = desks._token()
    if not tok:
        raise ValueError("no automatu Work Desks token found: set AUTOMATU_WORKDESKS_TOKEN or run workdesks init")
    headers = {"Authorization": "Bearer " + tok}
    with httpx.Client(timeout=TIMEOUT, transport=HTTP_TRANSPORT) as h:
        r = h.request(method, url + path, json=body, headers=headers)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        msg = data.get("error") or data.get("detail") or f"HTTP {r.status_code}"
        raise ValueError(msg)
    return data


def overview() -> dict:
    """Every group, whole, for the Groups window."""
    if missing():
        return {"up": False, "note": missing(), "groups": []}
    url = cloud_url()
    if url:
        try:
            return _http("GET", "/groups")
        except Exception as e:   # cloud unreachable or refused: said in the window, never a broken page
            return {"up": False, "note": f"Cloud groups ({url}) could not be read: {e}"[:300], "groups": []}
    try:
        g = _store()
        return {"up": True, "note": "", "groups": [g.view(x["name"]) for x in g.groups()]}
    except Exception as e:   # the database down: said in the window, never a broken page
        return {"up": False, "note": f"Work Desks' groups could not be read: {type(e).__name__}: {e}"[:300], "groups": []}


def make(name: str, members: list[str], codes: dict[str, str] | None = None) -> dict:
    if cloud_url():
        payload: dict = {"name": name, "members": members}
        if codes:
            payload["codes"] = codes
        return _http("POST", "/groups/make", payload)
    return _store().make_group(name, members, codes=codes)


def add(group: str, members: list[str], codes: dict[str, str] | None = None) -> dict:
    if cloud_url():
        payload: dict = {"group": group, "members": members}
        if codes:
            payload["codes"] = codes
        return _http("POST", "/groups/add", payload)
    return _store().add_members(group, members, codes=codes)


def set_code(name: str, code: str, group: str | None = None) -> dict:
    """Set or rotate a builder's secret code (stored hashed in Work Desks, t-ee0215aed4)."""
    grp = (group or "").strip() or None
    if cloud_url():
        return _http("POST", "/groups/code", {"name": name, "code": code, "group": grp})
    g = _store()
    if grp:
        g.check_member(grp, name)
        g.set_code(name, code)
        return g.view(grp)
    return g.set_code(name, code)


def remove(group: str, name: str) -> dict:
    """Remove a builder member from a group while keeping past messages (t-ee0215aed4)."""
    if cloud_url():
        return _http("POST", "/groups/remove", {"group": group, "name": name})
    return _store().remove_member(group, name)


def post(group: str, text: str, kind: str | None, to: list[str], motive: str | None) -> dict:
    """The user's own message, as User."""
    if cloud_url():
        return _http("POST", "/groups/post", {"group": group, "text": text, "kind": kind, "to": to, "motive": motive or None})
    return _store().post(group, USER, text, kind=kind, to=to, motive=motive or None)


def close(group: str, motive: str, conclusion: str) -> dict:
    """Only the user closes a motive."""
    if cloud_url():
        return _http("POST", "/groups/close", {"group": group, "motive": motive, "conclusion": conclusion})
    return _store().close(group, motive, conclusion)
