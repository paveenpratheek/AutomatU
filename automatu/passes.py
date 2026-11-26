"""One-time demo passes, 1-hour session unlock, and email alerts for the cloud
showcase (boxes 34 and 36, t-ffe932fcde, t-d7ad38cf69, t-1bd1f3c16e).

In cloud mode (AUTOMATU_MODE=cloud), unauthenticated callers receive the
server-side representation skeleton from automatu/representation.py so zero
real canvas notes, file paths, commit titles or GitX thoughts leave /api/*
(t-ffe932fcde). Redeeming a valid pass code binds an HttpOnly session cookie
that unlocks the real showcase routes for a bounded session window (1 hour by
default, AUTOMATU_PASS_TTL_HOURS=1, t-d7ad38cf69) even after all live Ask runs
are spent, gates GET /api/kd/ask to max_runs, and sends an SMTP email alert on
first redemption and on each live query.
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


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _ttl_state(first_used_at: datetime | None, now_utc: datetime | None = None) -> tuple[bool, str | None]:
    started = _as_utc(first_used_at)
    if started is None:
        return False, None
    now = now_utc or datetime.now(timezone.utc)
    exp = started + timedelta(seconds=pass_ttl_seconds())
    return now >= exp, exp.isoformat()


def _clean_code(code: str) -> str:
    return "".join(ch for ch in (code or "").strip().upper() if ch.isalnum())


def _format_code(raw8: str) -> str:
    return f"AU-{raw8[:4]}-{raw8[4:8]}"


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def create_pass(label: str, max_runs: int = 3) -> dict:
    """Issues a new one-time demo pass for a recruiter or reviewer, storing
    only its SHA-256 hash and a masked hint in Postgres."""
    label = (label or "").strip()
    if not label:
        raise ValueError("give a label naming who this demo pass is for (e.g. --label 'Google Recruiter')")
    if int(max_runs) < 1 or int(max_runs) > 100:
        raise ValueError("max_runs must be between 1 and 100")
    max_runs = int(max_runs)
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    code = _format_code(raw)
    hint = f"AU-{raw[:4]}-****"
    code_hash = _sha256(_clean_code(code))
    conn = db()
    row = conn.execute(
        "INSERT INTO demo_pass (code_hash, hint, label, max_runs) "
        "VALUES (%s, %s, %s, %s) RETURNING created_at",
        (code_hash, hint, label, max_runs),
    ).fetchone()
    return {
        "code": code,
        "hint": hint,
        "label": label,
        "max_runs": max_runs,
        "used_runs": 0,
        "remaining": max_runs,
        "created_at": row[0].isoformat() if row and row[0] else "",
    }


def _row_status(used_runs: int, max_runs: int, first_used_at, revoked_at) -> str:
    if revoked_at is not None:
        return "revoked"
    expired, _ = _ttl_state(first_used_at)
    if expired:
        return "expired"
    if used_runs >= max_runs:
        return "exhausted"
    if first_used_at is not None:
        return "active"
    return "unused"


def list_passes() -> list[dict]:
    """Lists every issued demo pass, newest first, without exposing raw codes."""
    rows = db().execute(
        "SELECT hint, label, max_runs, used_runs, created_at, first_used_at, last_used_at, revoked_at "
        "FROM demo_pass ORDER BY created_at DESC"
    ).fetchall()
    out = []
    for hint, label, max_runs, used_runs, created_at, first_used_at, last_used_at, revoked_at in rows:
        expired, expires_at = _ttl_state(first_used_at)
        out.append({
            "hint": hint,
            "label": label,
            "max_runs": max_runs,
            "used_runs": used_runs,
            "remaining": 0 if (revoked_at or expired) else max(0, max_runs - used_runs),
            "status": _row_status(used_runs, max_runs, first_used_at, revoked_at),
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
        "RETURNING hint, label, max_runs, used_runs, revoked_at",
        (_sha256(cleaned), q),
    ).fetchone()
    if not row and len(cleaned) == 6 and cleaned.startswith("AU"):
        prefix_hint = f"AU-{cleaned[2:]}-****"
        row = conn.execute(
            "UPDATE demo_pass SET revoked_at = COALESCE(revoked_at, now()) "
            "WHERE lower(hint) = lower(%s) "
            "RETURNING hint, label, max_runs, used_runs, revoked_at",
            (prefix_hint,),
        ).fetchone()
    if not row:
        raise ValueError(f"no demo pass found matching {code_or_hint!r}")
    hint, label, max_runs, used_runs, revoked_at = row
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
        "SELECT hint, label, max_runs, used_runs, first_used_at, revoked_at "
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
    hint, label, max_runs, used_runs, first_used_at, revoked_at = row
    if revoked_at is not None:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "revoked": True,
            "label": label,
            "hint": hint,
            "used_runs": used_runs,
            "max_runs": max_runs,
            "remaining": 0,
        }
    expired, expires_at = _ttl_state(first_used_at)
    if expired:
        return {
            "required": True,
            "unlocked": False,
            "active": False,
            "expired": True,
            "expires_at": expires_at,
            "label": label,
            "hint": hint,
            "used_runs": used_runs,
            "max_runs": max_runs,
            "remaining": 0,
        }
    rem = max(0, max_runs - used_runs)
    return {
        "required": True,
        "unlocked": True,
        "active": rem > 0,
        "exhausted": rem == 0,
        "expires_at": expires_at,
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": rem,
    }


def redeem_pass(code: str, existing_session: str | None = None, *, async_notify: bool = True) -> tuple[dict, str]:
    """Validates a pass code, binds a single browser session token to it for
    the 1-hour session window, and notifies the user by email."""
    cleaned = _clean_code(code)
    if not cleaned:
        raise ValueError("enter a pass code")
    code_hash = _sha256(cleaned)
    conn = db()
    row = conn.execute(
        "SELECT hint, label, max_runs, used_runs, session_hash, first_used_at, revoked_at "
        "FROM demo_pass WHERE code_hash = %s",
        (code_hash,),
    ).fetchone()
    if not row:
        raise ValueError("that pass code was not recognised")
    hint, label, max_runs, used_runs, session_hash, first_used_at, revoked_at = row
    if revoked_at is not None:
        raise ValueError("this pass code has been revoked")
    expired, _ = _ttl_state(first_used_at)
    if expired:
        raise ValueError("this pass code's 1-hour session has ended — enter your second pass code to continue")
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
    _, expires_at = _ttl_state(started)
    if first_used_at is None:
        notify_pass_event(
            "Pass redeemed",
            label=label,
            hint=hint,
            used_runs=used_runs,
            max_runs=max_runs,
            async_send=async_notify,
        )
    rem = max(0, max_runs - used_runs)
    status = {
        "ok": True,
        "required": True,
        "unlocked": True,
        "active": rem > 0,
        "exhausted": rem == 0,
        "expires_at": expires_at,
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": rem,
    }
    return status, token


def consume_run(session_token: str | None, question: str, only: str | None = "built", *, async_notify: bool = True) -> dict:
    """Atomically consumes one live query run from the caller's redeemed pass
    within its 1-hour session window and dispatches an email alert."""
    if not session_token:
        raise ValueError("enter your pass code (from the cover letter or resume) to run a live query")
    sh = _sha256(session_token)
    ttl = pass_ttl_seconds()
    conn = db()
    row = conn.execute(
        "UPDATE demo_pass "
        "SET used_runs = used_runs + 1, "
        "    first_used_at = COALESCE(first_used_at, now()), "
        "    last_used_at = now() "
        "WHERE session_hash = %s "
        "  AND revoked_at IS NULL "
        "  AND used_runs < max_runs "
        "  AND %s > 0 "
        "  AND (first_used_at IS NULL OR first_used_at + (%s * interval '1 second') > now()) "
        "RETURNING hint, label, used_runs, max_runs, first_used_at",
        (sh, ttl, ttl),
    ).fetchone()
    if not row:
        check = conn.execute(
            "SELECT label, max_runs, used_runs, first_used_at, revoked_at FROM demo_pass WHERE session_hash = %s",
            (sh,),
        ).fetchone()
        if not check:
            raise ValueError("enter your pass code (from the cover letter or resume) to run a live query")
        _, max_runs, used_runs, first_used_at, revoked_at = check
        if revoked_at is not None:
            raise ValueError("this pass code has been revoked")
        if _ttl_state(first_used_at)[0] or ttl <= 0:
            raise ValueError("this pass code's 1-hour session has ended — enter your second pass code to run a live query")
        raise ValueError(
            f"this pass code has used all {max_runs} of its live runs — "
            "the unlocked maps and citations remain open for the rest of your 1-hour session"
        )
    hint, label, used_runs, max_runs, first_used_at = row
    _, expires_at = _ttl_state(first_used_at)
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
    rem = max(0, max_runs - used_runs)
    return {
        "required": True,
        "unlocked": True,
        "active": rem > 0,
        "exhausted": rem == 0,
        "expires_at": expires_at,
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": rem,
    }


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
    async_send: bool = True,
) -> bool:
    """Formats and sends an email alert when someone redeems or uses a demo pass."""
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    rem = max(0, max_runs - used_runs)
    subject = f"[AutomatU Demo] {event}: {label} ({used_runs}/{max_runs} runs)"
    lines = [
        "AutomatU cloud showcase activity",
        "",
        f"Event:      {event}",
        f"Pass label: {label}",
        f"Pass hint:  {hint}",
        f"Runs used:  {used_runs} of {max_runs} ({rem} remaining)",
        f"Time:       {now_utc}",
    ]
    if question:
        scope = "built work only" if only == "built" else "plans included"
        lines.extend(["", f"Question ({scope}):", f"  {question}"])
    body = "\n".join(lines) + "\n"
    if not async_send:
        return _send_email_sync(subject, body)
    t = threading.Thread(target=_send_email_sync, args=(subject, body), daemon=True)
    t.start()
    return True
