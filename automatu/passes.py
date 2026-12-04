"""One-time demo passes, 1-hour session unlock, independent feature budgets, and
email alerts for the cloud showcase (boxes 34, 36, 43; t-ffe932fcde,
t-d7ad38cf69, t-1bd1f3c16e, t-ae91ac2916, t-1c7ca5ec95).

In cloud mode (AUTOMATU_MODE=cloud), unauthenticated callers receive the
server-side representation skeleton from automatu/representation.py so zero
real canvas notes, file paths, commit titles or GitX thoughts leave /api/*
(t-ffe932fcde). Redeeming a valid pass code binds an HttpOnly session cookie
that unlocks the real showcase routes for a bounded session window (1 hour by
default, AUTOMATU_PASS_TTL_HOURS=1, t-d7ad38cf69) even after live runs are
spent, gates:
  - GET /api/kd/ask to max_runs (default 3)
  - Cloud Hex Agents (Vertex AI Gemini Flash via adk-desk) to max_agent_runs (default 3)
  - Remote Showcase MCP (/mcp via Authorization: Bearer <pass-code>) to
    max_mcp_calls (default 5), max_mcp_chars (default 6000), and 1500 chars/call
and sends an SMTP email alert on redemption and each live query, agent question,
or MCP call.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import os
import secrets
import smtplib
import threading

from .store import db

COOKIE_NAME = "automatu_pass"
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
DEFAULT_TTL_HOURS = 1.0
DEFAULT_AGENT_RUNS = 3
DEFAULT_MCP_CALLS = 5
DEFAULT_MCP_CHARS = 6000
MCP_MAX_RESPONSE_CHARS = 1500
MCP_MIN_CALL_CHARS = 80


def pass_ttl_seconds() -> int:
    """Duration in seconds a redeemed pass keeps real showcase routes unlocked
    from first_used_at (default 1 hour, AUTOMATU_PASS_TTL_HOURS, t-d7ad38cf69)."""
    raw = (os.environ.get("AUTOMATU_PASS_TTL_HOURS") or "").strip()
    if not raw:
        return int(DEFAULT_TTL_HOURS * 3600)
    try:
        hours = float(raw)
    except ValueError:
        return int(DEFAULT_TTL_HOURS * 3600)
    if hours <= 0:
        return 0
    return max(1, int(round(hours * 3600)))


def mcp_public_url() -> str:
    pub = (os.environ.get("AUTOMATU_PUBLIC_URL") or "").strip().rstrip("/")
    return f"{pub}/mcp" if pub else "/mcp"


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _effective_ttl(ttl_seconds: int | None = None) -> int:
    return int(ttl_seconds) if ttl_seconds is not None else pass_ttl_seconds()


def _ttl_hours_val(eff_ttl: int) -> int | float:
    hrs = round(eff_ttl / 3600, 2)
    return int(hrs) if hrs == int(hrs) else hrs


def _ttl_phrase(eff_ttl: int) -> str:
    return f"{_ttl_hours_val(eff_ttl)}-hour"


def _ttl_state(
    first_used_at: datetime | None,
    now_utc: datetime | None = None,
    *,
    ttl_seconds: int | None = None,
) -> tuple[bool, str | None]:
    started = _as_utc(first_used_at)
    if started is None:
        return False, None
    eff = _effective_ttl(ttl_seconds)
    now = now_utc or datetime.now(timezone.utc)
    exp = started + timedelta(seconds=eff)
    return now >= exp, exp.isoformat()


def _clean_code(code: str) -> str:
    return "".join(ch for ch in (code or "").strip().upper() if ch.isalnum())


def _format_code(raw8: str) -> str:
    return f"AU-{raw8[:4]}-{raw8[4:8]}"


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _unlocked_status(
    *,
    hint: str,
    label: str,
    max_runs: int,
    used_runs: int,
    max_agent_runs: int,
    used_agent_runs: int,
    max_mcp_calls: int,
    used_mcp_calls: int,
    max_mcp_chars: int,
    used_mcp_chars: int,
    expires_at: str | None,
    ttl_seconds: int | None = None,
    ok: bool | None = None,
) -> dict:
    eff_ttl = _effective_ttl(ttl_seconds)
    rem = max(0, max_runs - used_runs)
    agent_rem = max(0, max_agent_runs - used_agent_runs)
    mcp_calls_rem = max(0, max_mcp_calls - used_mcp_calls)
    mcp_chars_rem = max(0, max_mcp_chars - used_mcp_chars)
    out = {
        "required": True,
        "unlocked": True,
        "active": rem > 0,
        "exhausted": rem == 0,
        "expires_at": expires_at,
        "ttl_seconds": eff_ttl,
        "ttl_hours": _ttl_hours_val(eff_ttl),
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": rem,
        "used_agent_runs": used_agent_runs,
        "max_agent_runs": max_agent_runs,
        "agent_remaining": agent_rem,
        "used_mcp_calls": used_mcp_calls,
        "max_mcp_calls": max_mcp_calls,
        "mcp_calls_remaining": mcp_calls_rem,
        "used_mcp_chars": used_mcp_chars,
        "max_mcp_chars": max_mcp_chars,
        "mcp_chars_remaining": mcp_chars_rem,
        "mcp_url": mcp_public_url(),
    }
    if ok is not None:
        out["ok"] = ok
    return out


def create_pass(
    label: str,
    max_runs: int = 3,
    max_agent_runs: int = DEFAULT_AGENT_RUNS,
    max_mcp_calls: int = DEFAULT_MCP_CALLS,
    max_mcp_chars: int = DEFAULT_MCP_CHARS,
    hours: float | None = None,
) -> dict:
    """Issues a new one-time demo pass for a recruiter or reviewer, storing
    only its SHA-256 hash and a masked hint in Postgres."""
    label = (label or "").strip()
    if not label:
        raise ValueError("give a label naming who this demo pass is for (e.g. --label 'Google Recruiter')")
    if int(max_runs) < 1 or int(max_runs) > 100:
        raise ValueError("max_runs must be between 1 and 100")
    if int(max_agent_runs) < 0 or int(max_agent_runs) > 100:
        raise ValueError("max_agent_runs must be between 0 and 100")
    if int(max_mcp_calls) < 0 or int(max_mcp_calls) > 100:
        raise ValueError("max_mcp_calls must be between 0 and 100")
    if int(max_mcp_chars) < 0 or int(max_mcp_chars) > 50000:
        raise ValueError("max_mcp_chars must be between 0 and 50000")
    ttl_sec: int | None = None
    if hours is not None:
        h_val = float(hours)
        if h_val <= 0 or h_val > 168:
            raise ValueError("hours must be greater than 0 and at most 168")
        ttl_sec = max(1, int(round(h_val * 3600)))
    max_runs = int(max_runs)
    max_agent_runs = int(max_agent_runs)
    max_mcp_calls = int(max_mcp_calls)
    max_mcp_chars = int(max_mcp_chars)
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    code = _format_code(raw)
    hint = f"AU-{raw[:4]}-****"
    code_hash = _sha256(_clean_code(code))
    conn = db()
    row = conn.execute(
        "INSERT INTO demo_pass "
        "(code_hash, hint, label, max_runs, max_agent_runs, max_mcp_calls, max_mcp_chars, ttl_seconds) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING created_at",
        (code_hash, hint, label, max_runs, max_agent_runs, max_mcp_calls, max_mcp_chars, ttl_sec),
    ).fetchone()
    eff_ttl = _effective_ttl(ttl_sec)
    return {
        "code": code,
        "hint": hint,
        "label": label,
        "max_runs": max_runs,
        "used_runs": 0,
        "remaining": max_runs,
        "max_agent_runs": max_agent_runs,
        "used_agent_runs": 0,
        "agent_remaining": max_agent_runs,
        "max_mcp_calls": max_mcp_calls,
        "used_mcp_calls": 0,
        "mcp_calls_remaining": max_mcp_calls,
        "max_mcp_chars": max_mcp_chars,
        "used_mcp_chars": 0,
        "mcp_chars_remaining": max_mcp_chars,
        "ttl_seconds": eff_ttl,
        "ttl_hours": _ttl_hours_val(eff_ttl),
        "created_at": row[0].isoformat() if row and row[0] else "",
    }


def _row_status(
    used_runs: int,
    max_runs: int,
    first_used_at,
    revoked_at,
    *,
    used_agent_runs: int = 0,
    max_agent_runs: int = 0,
    used_mcp_calls: int = 0,
    max_mcp_calls: int = 0,
    used_mcp_chars: int = 0,
    max_mcp_chars: int = 0,
    ttl_seconds: int | None = None,
) -> str:
    if revoked_at is not None:
        return "revoked"
    expired, _ = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    if expired:
        return "expired"
    mcp_exhausted = (used_mcp_calls >= max_mcp_calls) or (used_mcp_chars >= max_mcp_chars)
    if used_runs >= max_runs and used_agent_runs >= max_agent_runs and mcp_exhausted:
        return "exhausted"
    if first_used_at is not None:
        return "active"
    return "unused"


def list_passes() -> list[dict]:
    """Lists every issued demo pass, newest first, without exposing raw codes."""
    rows = db().execute(
        "SELECT hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
        "       max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, "
        "       created_at, first_used_at, last_used_at, revoked_at "
        "FROM demo_pass ORDER BY created_at DESC"
    ).fetchall()
    out = []
    for (
        hint,
        label,
        max_runs,
        used_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        created_at,
        first_used_at,
        last_used_at,
        revoked_at,
    ) in rows:
        eff_ttl = _effective_ttl(ttl_seconds)
        expired, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
        dead = bool(revoked_at or expired)
        out.append({
            "hint": hint,
            "label": label,
            "max_runs": max_runs,
            "used_runs": used_runs,
            "remaining": 0 if dead else max(0, max_runs - used_runs),
            "max_agent_runs": max_agent_runs,
            "used_agent_runs": used_agent_runs,
            "agent_remaining": 0 if dead else max(0, max_agent_runs - used_agent_runs),
            "max_mcp_calls": max_mcp_calls,
            "used_mcp_calls": used_mcp_calls,
            "mcp_calls_remaining": 0 if dead else max(0, max_mcp_calls - used_mcp_calls),
            "max_mcp_chars": max_mcp_chars,
            "used_mcp_chars": used_mcp_chars,
            "mcp_chars_remaining": 0 if dead else max(0, max_mcp_chars - used_mcp_chars),
            "ttl_seconds": eff_ttl,
            "ttl_hours": _ttl_hours_val(eff_ttl),
            "status": _row_status(
                used_runs,
                max_runs,
                first_used_at,
                revoked_at,
                used_agent_runs=used_agent_runs,
                max_agent_runs=max_agent_runs,
                used_mcp_calls=used_mcp_calls,
                max_mcp_calls=max_mcp_calls,
                used_mcp_chars=used_mcp_chars,
                max_mcp_chars=max_mcp_chars,
                ttl_seconds=ttl_seconds,
            ),
            "created_at": created_at.isoformat() if created_at else None,
            "first_used_at": first_used_at.isoformat() if first_used_at else None,
            "last_used_at": last_used_at.isoformat() if last_used_at else None,
            "expires_at": expires_at,
            "revoked_at": revoked_at.isoformat() if revoked_at else None,
        })
    return out


def revoke_pass(code_or_hint: str) -> dict:
    """Revokes a demo pass by its full code or by its AU-XXXX-**** hint."""
    q = (code_or_hint or "").strip()
    if not q:
        raise ValueError("give the pass code or its hint (e.g. AU-7F4K-****) to revoke")
    conn = db()
    cleaned = _clean_code(q)
    row = conn.execute(
        "UPDATE demo_pass SET revoked_at = COALESCE(revoked_at, now()) "
        "WHERE code_hash = %s OR lower(hint) = lower(%s) "
        "RETURNING hint, label, max_runs, used_runs, revoked_at, session_hash",
        (_sha256(cleaned), q),
    ).fetchone()
    if not row and len(cleaned) == 6 and cleaned.startswith("AU"):
        prefix_hint = f"AU-{cleaned[2:]}-****"
        row = conn.execute(
            "UPDATE demo_pass SET revoked_at = COALESCE(revoked_at, now()) "
            "WHERE lower(hint) = lower(%s) "
            "RETURNING hint, label, max_runs, used_runs, revoked_at, session_hash",
            (prefix_hint,),
        ).fetchone()
    if not row:
        raise ValueError(f"no demo pass found matching {code_or_hint!r}")
    hint, label, max_runs, used_runs, revoked_at, session_hash = row
    if session_hash:
        conn.execute("DELETE FROM cloud_hex_chat WHERE session_hash = %s", (session_hash,))
    return {
        "hint": hint,
        "label": label,
        "max_runs": max_runs,
        "used_runs": used_runs,
        "remaining": 0,
        "status": "revoked",
        "revoked_at": revoked_at.isoformat() if revoked_at else None,
    }


def pass_status(session_token: str | None, *, cloud: bool) -> dict:
    """What the page and cloud routes check: `unlocked` gates real showcase
    data for the 1-hour session window; `active` gates live /api/kd/ask runs."""
    if not cloud:
        return {
            "required": False,
            "unlocked": True,
            "active": True,
            "label": "",
            "hint": "",
            "used_runs": 0,
            "max_runs": 0,
            "remaining": 0,
        }
    if not session_token:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "label": "",
            "hint": "",
            "used_runs": 0,
            "max_runs": 0,
            "remaining": 0,
        }
    row = db().execute(
        "SELECT hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
        "       max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, "
        "       first_used_at, revoked_at "
        "FROM demo_pass WHERE session_hash = %s",
        (_sha256(session_token),),
    ).fetchone()
    if not row:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "label": "",
            "hint": "",
            "used_runs": 0,
            "max_runs": 0,
            "remaining": 0,
        }
    (
        hint,
        label,
        max_runs,
        used_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        first_used_at,
        revoked_at,
    ) = row
    eff_ttl = _effective_ttl(ttl_seconds)
    if revoked_at is not None:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "revoked": True,
            "ttl_seconds": eff_ttl,
            "ttl_hours": _ttl_hours_val(eff_ttl),
            "label": label,
            "hint": hint,
            "used_runs": used_runs,
            "max_runs": max_runs,
            "remaining": 0,
        }
    expired, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    if expired or eff_ttl <= 0:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "expired": True,
            "expires_at": expires_at,
            "ttl_seconds": eff_ttl,
            "ttl_hours": _ttl_hours_val(eff_ttl),
            "label": label,
            "hint": hint,
            "used_runs": used_runs,
            "max_runs": max_runs,
            "remaining": 0,
        }
    return _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )


def redeem_pass(code: str, existing_session: str | None = None, *, async_notify: bool = True) -> tuple[dict, str]:
    """Validates a pass code, binds a single browser session token to it for
    its configured session window, and notifies the user by email."""
    cleaned = _clean_code(code)
    if not cleaned:
        raise ValueError("enter a pass code")
    code_hash = _sha256(cleaned)
    conn = db()
    row = conn.execute(
        "SELECT hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
        "       max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, "
        "       session_hash, first_used_at, revoked_at "
        "FROM demo_pass WHERE code_hash = %s",
        (code_hash,),
    ).fetchone()
    if not row:
        raise ValueError("that pass code was not recognised")
    (
        hint,
        label,
        max_runs,
        used_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        session_hash,
        first_used_at,
        revoked_at,
    ) = row
    if revoked_at is not None:
        raise ValueError("this pass code has been revoked")
    eff_ttl = _effective_ttl(ttl_seconds)
    expired, _ = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    if expired or eff_ttl <= 0:
        raise ValueError(f"this pass code's {_ttl_phrase(eff_ttl)} session has ended — enter your second pass code to continue")
    same_browser = bool(session_hash and existing_session and _sha256(existing_session) == session_hash)
    if session_hash and not same_browser:
        raise ValueError("this one-time pass code has already been redeemed in another session")
    if not same_browser and used_runs >= max_runs:
        raise ValueError(f"this pass code has already used all {max_runs} of its live runs")

    token = existing_session if same_browser and existing_session else secrets.token_urlsafe(24)
    new_hash = _sha256(token)
    updated = conn.execute(
        "UPDATE demo_pass "
        "SET session_hash = %s, first_used_at = COALESCE(first_used_at, now()), last_used_at = now() "
        "WHERE code_hash = %s RETURNING first_used_at",
        (new_hash, code_hash),
    ).fetchone()
    started = updated[0] if updated else first_used_at
    _, expires_at = _ttl_state(started, ttl_seconds=ttl_seconds)
    if first_used_at is None:
        notify_pass_event(
            "Pass redeemed",
            label=label,
            hint=hint,
            used_runs=used_runs,
            max_runs=max_runs,
            async_send=async_notify,
        )
    status = _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
        ok=True,
    )
    return status, token


def consume_run(session_token: str | None, question: str, only: str | None = "built", *, async_notify: bool = True) -> dict:
    """Atomically consumes one live query run from the caller's redeemed pass
    within its session window and dispatches an email alert."""
    if not session_token:
        raise ValueError("enter your pass code (from the cover letter or resume) to run a live query")
    sh = _sha256(session_token)
    default_ttl = pass_ttl_seconds()
    conn = db()
    row = conn.execute(
        "UPDATE demo_pass "
        "SET used_runs = used_runs + 1, "
        "    first_used_at = COALESCE(first_used_at, now()), "
        "    last_used_at = now() "
        "WHERE session_hash = %s "
        "  AND revoked_at IS NULL "
        "  AND used_runs < max_runs "
        "  AND COALESCE(ttl_seconds, %s) > 0 "
        "  AND (first_used_at IS NULL OR first_used_at + (COALESCE(ttl_seconds, %s) * interval '1 second') > now()) "
        "RETURNING hint, label, used_runs, max_runs, max_agent_runs, used_agent_runs, "
        "          max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, first_used_at",
        (sh, default_ttl, default_ttl),
    ).fetchone()
    if not row:
        check = conn.execute(
            "SELECT label, max_runs, used_runs, ttl_seconds, first_used_at, revoked_at FROM demo_pass WHERE session_hash = %s",
            (sh,),
        ).fetchone()
        if not check:
            raise ValueError("enter your pass code (from the cover letter or resume) to run a live query")
        _, max_runs, used_runs, ttl_seconds, first_used_at, revoked_at = check
        eff_ttl = _effective_ttl(ttl_seconds)
        phrase = _ttl_phrase(eff_ttl)
        if revoked_at is not None:
            raise ValueError("this pass code has been revoked")
        if _ttl_state(first_used_at, ttl_seconds=ttl_seconds)[0] or eff_ttl <= 0:
            raise ValueError(f"this pass code's {phrase} session has ended — enter your second pass code to run a live query")
        raise ValueError(
            f"this pass code has used all {max_runs} of its live runs — "
            f"the unlocked maps and citations remain open for the rest of your {phrase} session"
        )
    (
        hint,
        label,
        used_runs,
        max_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        first_used_at,
    ) = row
    _, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    notify_pass_event(
        "Live query run",
        label=label,
        hint=hint,
        used_runs=used_runs,
        max_runs=max_runs,
        question=question,
        only=only,
        async_send=async_notify,
    )
    return _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )


def consume_agent_run(
    session_token: str | None,
    canvas: str,
    question: str,
    *,
    async_notify: bool = True,
) -> dict:
    """Atomically consumes one Cloud Hex Agent question (Vertex AI Gemini Flash),
    tracked separately from Knowledge Desk Ask's max_runs (t-ae91ac2916)."""
    if not session_token:
        raise ValueError("enter your pass code (from the cover letter or resume) to ask a Cloud Hex Agent")
    sh = _sha256(session_token)
    default_ttl = pass_ttl_seconds()
    conn = db()
    row = conn.execute(
        "UPDATE demo_pass "
        "SET used_agent_runs = used_agent_runs + 1, "
        "    first_used_at = COALESCE(first_used_at, now()), "
        "    last_used_at = now() "
        "WHERE session_hash = %s "
        "  AND revoked_at IS NULL "
        "  AND used_agent_runs < max_agent_runs "
        "  AND COALESCE(ttl_seconds, %s) > 0 "
        "  AND (first_used_at IS NULL OR first_used_at + (COALESCE(ttl_seconds, %s) * interval '1 second') > now()) "
        "RETURNING hint, label, used_runs, max_runs, max_agent_runs, used_agent_runs, "
        "          max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, first_used_at",
        (sh, default_ttl, default_ttl),
    ).fetchone()
    if not row:
        check = conn.execute(
            "SELECT label, max_agent_runs, used_agent_runs, ttl_seconds, first_used_at, revoked_at "
            "FROM demo_pass WHERE session_hash = %s",
            (sh,),
        ).fetchone()
        if not check:
            raise ValueError("enter your pass code (from the cover letter or resume) to ask a Cloud Hex Agent")
        _, max_agent_runs, used_agent_runs, ttl_seconds, first_used_at, revoked_at = check
        eff_ttl = _effective_ttl(ttl_seconds)
        phrase = _ttl_phrase(eff_ttl)
        if revoked_at is not None:
            raise ValueError("this pass code has been revoked")
        if _ttl_state(first_used_at, ttl_seconds=ttl_seconds)[0] or eff_ttl <= 0:
            raise ValueError(f"this pass code's {phrase} session has ended — enter your second pass code to continue")
        raise ValueError(
            f"this pass code has used all {max_agent_runs} of its Cloud Hex Agent questions — "
            f"Knowledge Desk Ask and the unlocked maps remain available for your {phrase} session"
        )
    (
        hint,
        label,
        used_runs,
        max_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        first_used_at,
    ) = row
    _, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    agent_rem = max(0, max_agent_runs - used_agent_runs)
    notify_pass_event(
        "Cloud Hex Agent question",
        label=label,
        hint=hint,
        used_runs=used_agent_runs,
        max_runs=max_agent_runs,
        unit="agent questions",
        extra_lines=[
            f"Hex / Canvas: {canvas}",
            f"Question:     {question}",
            f"Remaining:    {agent_rem} of {max_agent_runs} Hex Agent questions left",
        ],
        async_send=async_notify,
    )
    return _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )


# ------------------------------------------------------------- remote showcase MCP pass budgets (t-1c7ca5ec95)

def check_mcp_pass(code: str) -> dict:
    """Validates a raw pass code from Authorization: Bearer <pass-code> without
    consuming a tool call (used for MCP handshake and tools/list)."""
    cleaned = _clean_code(code)
    if not cleaned:
        raise ValueError("Authorization: Bearer <pass-code> is required")
    row = db().execute(
        "SELECT hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
        "       max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, "
        "       first_used_at, revoked_at "
        "FROM demo_pass WHERE code_hash = %s",
        (_sha256(cleaned),),
    ).fetchone()
    if not row:
        raise ValueError("that pass code was not recognised")
    (
        hint,
        label,
        max_runs,
        used_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        first_used_at,
        revoked_at,
    ) = row
    if revoked_at is not None:
        raise ValueError("this pass code has been revoked")
    eff_ttl = _effective_ttl(ttl_seconds)
    expired, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    if expired or eff_ttl <= 0:
        raise ValueError(f"this pass code's {_ttl_phrase(eff_ttl)} session has ended")
    return _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )


def reserve_mcp_call(code: str, tool_name: str) -> tuple[dict, int]:
    """Atomically reserves one remote Showcase MCP tool call before executing
    the tool, enforcing call count, remaining char budget, revocation, and TTL."""
    cleaned = _clean_code(code)
    if not cleaned:
        raise ValueError("Authorization: Bearer <pass-code> is required")
    ch = _sha256(cleaned)
    default_ttl = pass_ttl_seconds()
    conn = db()
    row = conn.execute(
        "UPDATE demo_pass "
        "SET used_mcp_calls = used_mcp_calls + 1, "
        "    first_used_at = COALESCE(first_used_at, now()), "
        "    last_used_at = now() "
        "WHERE code_hash = %s "
        "  AND revoked_at IS NULL "
        "  AND used_mcp_calls < max_mcp_calls "
        "  AND used_mcp_chars < max_mcp_chars "
        "  AND (max_mcp_chars - used_mcp_chars) >= LEAST(max_mcp_chars, %s) "
        "  AND COALESCE(ttl_seconds, %s) > 0 "
        "  AND (first_used_at IS NULL OR first_used_at + (COALESCE(ttl_seconds, %s) * interval '1 second') > now()) "
        "RETURNING hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
        "          max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, first_used_at",
        (ch, MCP_MIN_CALL_CHARS, default_ttl, default_ttl),
    ).fetchone()
    if not row:
        check = conn.execute(
            "SELECT max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, first_used_at, revoked_at "
            "FROM demo_pass WHERE code_hash = %s",
            (ch,),
        ).fetchone()
        if not check:
            raise ValueError("that pass code was not recognised")
        max_calls, used_calls, max_chars, used_chars, ttl_seconds, first_used_at, revoked_at = check
        eff_ttl = _effective_ttl(ttl_seconds)
        if revoked_at is not None:
            raise ValueError("this pass code has been revoked")
        if _ttl_state(first_used_at, ttl_seconds=ttl_seconds)[0] or eff_ttl <= 0:
            raise ValueError(f"this pass code's {_ttl_phrase(eff_ttl)} session has ended")
        if used_calls >= max_calls:
            raise ValueError(
                f"Showcase MCP call limit reached ({used_calls}/{max_calls} calls used). "
                "The author can walk through deeper backend internals live."
            )
        raise ValueError(
            f"Showcase MCP character budget reached ({used_chars}/{max_chars} chars used). "
            "The author can walk through deeper backend internals live."
        )
    (
        hint,
        label,
        max_runs,
        used_runs,
        max_agent_runs,
        used_agent_runs,
        max_mcp_calls,
        used_mcp_calls,
        max_mcp_chars,
        used_mcp_chars,
        ttl_seconds,
        first_used_at,
    ) = row
    _, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    allowed_chars = min(MCP_MAX_RESPONSE_CHARS, max(0, max_mcp_chars - used_mcp_chars))
    status = _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=used_mcp_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )
    return status, allowed_chars


def _truncate_chars(text: str, cap: int) -> str:
    if cap <= 0:
        return ""
    if len(text) <= cap:
        return text
    suffix = "… [truncated]"
    if cap <= len(suffix) + 1:
        return text[:cap]
    return text[: cap - len(suffix)].rstrip() + suffix


def _fit_with_mcp_footer(
    body: str,
    cap: int,
    *,
    calls_rem: int,
    max_calls: int,
    rem_before: int,
    max_chars: int,
) -> str:
    if cap <= 0:
        return ""
    probe = f"\n\n[Showcase MCP budget: {calls_rem}/{max_calls} calls left, {rem_before}/{max_chars} chars left]"
    if len(probe) + 24 > cap:
        return _truncate_chars(body, cap)
    trimmed = _truncate_chars(body, cap - len(probe))
    rem_after = max(0, rem_before - (len(trimmed) + len(probe)))
    footer = f"\n\n[Showcase MCP budget: {calls_rem}/{max_calls} calls left, {rem_after}/{max_chars} chars left]"
    rem_exact = max(0, rem_before - (len(trimmed) + len(footer)))
    footer = f"\n\n[Showcase MCP budget: {calls_rem}/{max_calls} calls left, {rem_exact}/{max_chars} chars left]"
    out = trimmed + footer
    return _truncate_chars(out, cap) if len(out) > cap else out


def record_mcp_chars(
    code: str,
    tool_name: str,
    text: str,
    *,
    detail: str = "",
    async_notify: bool = True,
) -> tuple[str, dict]:
    """Atomically enforces the per-call (1500) and cumulative (max_mcp_chars)
    character ceilings under row lock, appends the remaining budget line inside
    the ceiling, records used_mcp_chars, and fires an email alert."""
    cleaned = _clean_code(code)
    ch = _sha256(cleaned)
    conn = db()
    with conn.transaction():
        row = conn.execute(
            "SELECT hint, label, max_runs, used_runs, max_agent_runs, used_agent_runs, "
            "       max_mcp_calls, used_mcp_calls, max_mcp_chars, used_mcp_chars, ttl_seconds, first_used_at "
            "FROM demo_pass WHERE code_hash = %s FOR UPDATE",
            (ch,),
        ).fetchone()
        if not row:
            raise ValueError("that pass code was not recognised")
        (
            hint,
            label,
            max_runs,
            used_runs,
            max_agent_runs,
            used_agent_runs,
            max_mcp_calls,
            used_mcp_calls,
            max_mcp_chars,
            used_mcp_chars,
            ttl_seconds,
            first_used_at,
        ) = row
        rem_before = max(0, max_mcp_chars - used_mcp_chars)
        cap = min(MCP_MAX_RESPONSE_CHARS, rem_before)
        calls_rem = max(0, max_mcp_calls - used_mcp_calls)
        final_text = _fit_with_mcp_footer(
            text,
            cap,
            calls_rem=calls_rem,
            max_calls=max_mcp_calls,
            rem_before=rem_before,
            max_chars=max_mcp_chars,
        )
        new_used_chars = used_mcp_chars + len(final_text)
        conn.execute(
            "UPDATE demo_pass SET used_mcp_chars = %s, last_used_at = now() WHERE code_hash = %s",
            (new_used_chars, ch),
        )
    _, expires_at = _ttl_state(first_used_at, ttl_seconds=ttl_seconds)
    extra = [
        f"MCP tool:   {tool_name}",
        f"Chars sent: {len(final_text)} ({new_used_chars}/{max_mcp_chars} total used)",
    ]
    if detail:
        extra.append(f"Detail:     {detail}")
    notify_pass_event(
        f"Showcase MCP ({tool_name})",
        label=label,
        hint=hint,
        used_runs=used_mcp_calls,
        max_runs=max_mcp_calls,
        unit="MCP calls",
        extra_lines=extra,
        async_send=async_notify,
    )
    status = _unlocked_status(
        hint=hint,
        label=label,
        max_runs=max_runs,
        used_runs=used_runs,
        max_agent_runs=max_agent_runs,
        used_agent_runs=used_agent_runs,
        max_mcp_calls=max_mcp_calls,
        used_mcp_calls=used_mcp_calls,
        max_mcp_chars=max_mcp_chars,
        used_mcp_chars=new_used_chars,
        expires_at=expires_at,
        ttl_seconds=ttl_seconds,
    )
    return final_text, status


def _send_email_sync(subject: str, body: str) -> bool:
    """Sends a plain-text alert email over SMTP (SSL on 465 by default, or
    plain/STARTTLS when AUTOMATU_SMTP_SSL=0 for local test servers)."""
    user = (os.environ.get("AUTOMATU_SMTP_USER") or "").strip()
    password = (os.environ.get("AUTOMATU_SMTP_PASSWORD") or "").strip()
    to_addr = (os.environ.get("AUTOMATU_ALERT_EMAIL_TO") or user).strip()
    host = (os.environ.get("AUTOMATU_SMTP_HOST") or "smtp.gmail.com").strip()
    port = int((os.environ.get("AUTOMATU_SMTP_PORT") or "465").strip())
    use_ssl = (os.environ.get("AUTOMATU_SMTP_SSL") or "1").strip().lower() not in ("0", "false", "no")
    if not to_addr or (use_ssl and (not user or not password)):
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user or to_addr
    msg["To"] = to_addr
    msg.set_content(body)
    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=5) as smtp:
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=5) as smtp:
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
        return True
    except Exception:
        return False


def notify_pass_event(
    event: str,
    *,
    label: str,
    hint: str,
    used_runs: int,
    max_runs: int,
    question: str = "",
    only: str | None = "built",
    unit: str = "runs",
    extra_lines: list[str] | None = None,
    async_send: bool = True,
) -> bool:
    """Formats and sends an email alert when someone redeems or uses a demo pass."""
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    rem = max(0, max_runs - used_runs)
    subject = f"[AutomatU Demo] {event}: {label} ({used_runs}/{max_runs} {unit})"
    lines = [
        "AutomatU cloud showcase activity",
        "",
        f"Event:      {event}",
        f"Pass label: {label}",
        f"Pass hint:  {hint}",
        f"Usage:      {used_runs} of {max_runs} {unit} ({rem} remaining)",
        f"Time:       {now_utc}",
    ]
    if question:
        scope = "built work only" if only == "built" else "plans included"
        lines.extend(["", f"Question ({scope}):", f"  {question}"])
    if extra_lines:
        lines.append("")
        lines.extend(extra_lines)
    body = "\n".join(lines) + "\n"
    if not async_send:
        return _send_email_sync(subject, body)
    t = threading.Thread(target=_send_email_sync, args=(subject, body), daemon=True)
    t.start()
    return True
