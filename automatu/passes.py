"""One-time demo passes and email alerts for the cloud showcase (box 34,
t-e19876826c, t-b4091b773e).

In cloud showcase mode (AUTOMATU_MODE=cloud), the read-only hexagon maps
(Main, Code, Relations, Timeline, Canvas, Notices, Agents) stay open to every
visitor without a code because they read pre-computed rows from showcase_answer
at zero Vertex AI cost (t-b4091b773e). Running a live query in the Knowledge
Desk Ask section (/api/kd/ask) requires a redeemed demo pass with remaining
runs, bounds cloud usage to max_runs, and sends the user an SMTP email alert
when a pass is redeemed or used (t-e19876826c).
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import os
import secrets
import smtplib
import threading

from .store import db

COOKIE_NAME = "automatu_pass"
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _clean_code(code: str) -> str:
    return "".join(ch for ch in (code or "").strip().upper() if ch.isalnum())


def _format_code(raw8: str) -> str:
    return f"AU-{raw8[:4]}-{raw8[4:8]}"


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def create_pass(label: str, max_runs: int = 3) -> dict:
    """Issues a new one-time demo pass for a recruiter or reviewer, storing
    only its SHA-256 hash and a masked hint in Postgres (t-e19876826c)."""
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
        out.append({
            "hint": hint,
            "label": label,
            "max_runs": max_runs,
            "used_runs": used_runs,
            "remaining": 0 if revoked_at else max(0, max_runs - used_runs),
            "status": _row_status(used_runs, max_runs, first_used_at, revoked_at),
            "created_at": created_at.isoformat() if created_at else None,
            "first_used_at": first_used_at.isoformat() if first_used_at else None,
            "last_used_at": last_used_at.isoformat() if last_used_at else None,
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
    """What the page reads at /api/pass to know whether a demo pass is needed
    and how many live runs remain on this browser's redeemed pass."""
    if not cloud:
        return {"required": False, "active": True, "label": "", "hint": "", "used_runs": 0, "max_runs": 0, "remaining": 0}
    if not session_token:
        return {"required": True, "active": False, "label": "", "hint": "", "used_runs": 0, "max_runs": 0, "remaining": 0}
    row = db().execute(
        "SELECT hint, label, max_runs, used_runs, revoked_at FROM demo_pass WHERE session_hash = %s",
        (_sha256(session_token),),
    ).fetchone()
    if not row:
        return {"required": True, "active": False, "label": "", "hint": "", "used_runs": 0, "max_runs": 0, "remaining": 0}
    hint, label, max_runs, used_runs, revoked_at = row
    if revoked_at is not None:
        return {"required": True, "active": False, "revoked": True, "label": label, "hint": hint,
                "used_runs": used_runs, "max_runs": max_runs, "remaining": 0}
    rem = max(0, max_runs - used_runs)
    return {
        "required": True,
        "active": rem > 0,
        "exhausted": rem == 0,
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": rem,
    }


def redeem_pass(code: str, existing_session: str | None = None, *, async_notify: bool = True) -> tuple[dict, str]:
    """Validates a pass code, binds a browser session token to it, and notifies
    the user by email (t-e19876826c)."""
    cleaned = _clean_code(code)
    if not cleaned:
        raise ValueError("enter a demo pass code")
    code_hash = _sha256(cleaned)
    conn = db()
    row = conn.execute(
        "SELECT hint, label, max_runs, used_runs, session_hash, first_used_at, revoked_at "
        "FROM demo_pass WHERE code_hash = %s",
        (code_hash,),
    ).fetchone()
    if not row:
        raise ValueError("that demo pass code was not recognised")
    hint, label, max_runs, used_runs, session_hash, first_used_at, revoked_at = row
    if revoked_at is not None:
        raise ValueError("this demo pass has been revoked")
    if used_runs >= max_runs:
        raise ValueError(f"this demo pass has already used all {max_runs} of its live runs — the maps remain open to explore")
    token = existing_session if (existing_session and _sha256(existing_session) == session_hash) else secrets.token_urlsafe(24)
    new_hash = _sha256(token)
    conn.execute(
        "UPDATE demo_pass SET session_hash = %s, first_used_at = COALESCE(first_used_at, now()), last_used_at = now() "
        "WHERE code_hash = %s",
        (new_hash, code_hash),
    )
    if first_used_at is None:
        notify_pass_event(
            "Pass redeemed",
            label=label,
            hint=hint,
            used_runs=used_runs,
            max_runs=max_runs,
            async_send=async_notify,
        )
    status = {
        "ok": True,
        "required": True,
        "active": True,
        "label": label,
        "hint": hint,
        "used_runs": used_runs,
        "max_runs": max_runs,
        "remaining": max_runs - used_runs,
    }
    return status, token


def consume_run(session_token: str | None, question: str, only: str | None = "built", *, async_notify: bool = True) -> dict:
    """Atomically consumes one live query run from the caller's redeemed pass
    and dispatches an email alert naming the pass and question asked."""
    if not session_token:
        raise ValueError("enter your demo pass code to run a live query")
    sh = _sha256(session_token)
    conn = db()
    row = conn.execute(
        "UPDATE demo_pass "
        "SET used_runs = used_runs + 1, "
        "    first_used_at = COALESCE(first_used_at, now()), "
        "    last_used_at = now() "
        "WHERE session_hash = %s AND revoked_at IS NULL AND used_runs < max_runs "
        "RETURNING hint, label, used_runs, max_runs",
        (sh,),
    ).fetchone()
    if not row:
        check = conn.execute(
            "SELECT label, max_runs, used_runs, revoked_at FROM demo_pass WHERE session_hash = %s",
            (sh,),
        ).fetchone()
        if not check:
            raise ValueError("enter your demo pass code to run a live query")
        _, max_runs, used_runs, revoked_at = check
        if revoked_at is not None:
            raise ValueError("this demo pass has been revoked")
        raise ValueError(f"this demo pass has used all {max_runs} of its live runs — the maps remain open to explore")
    hint, label, used_runs, max_runs = row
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
        "active": rem > 0,
        "exhausted": rem == 0,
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
