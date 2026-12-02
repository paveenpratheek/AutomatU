"""Pass-gated, tightly budgeted remote Showcase MCP over stateless Streamable HTTP
(t-1c7ca5ec95).

Mounted at POST/GET/DELETE /mcp on automatu-web when AUTOMATU_MODE=cloud.
Recruiters and reviewers who hold a Pass Code can point their own Claude Code
or Antigravity/Gemini MCP client at https://<automatu-web>/mcp with:

    Authorization: Bearer <pass-code>

Anti-scraping & privacy guardrails enforced server-side:
- Missing, invalid, revoked, or 1-hour-expired pass codes get HTTP 401 before
  any MCP handshake or tool list is served.
- Exposes ONLY 3 high-level read-only tools:
    1. canvases()                — showcased project names & summary counts
    2. outline(canvas, totem?)   — totem/sub-totem/box titles only (no inner text/code)
    3. ask(question, canvas?)    — top 3 concise cited sentences from Knowledge Desk (built work only)
  NEVER exposes `box` full dumps, `shelf`, raw code regions, commits, or GitX thoughts.
- Hard atomic caps stored in Cloud SQL `demo_pass`:
    * max_mcp_calls = 5 (configurable per pass)
    * max_mcp_chars = 6000 (~900-1100 words / ~1.5K tokens total across the pass)
    * 1500 chars maximum per single tool response
- Fires an SMTP email alert on each MCP tool call with pass label, tool name,
  chars returned, and remaining budget.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from contextvars import ContextVar
import json
import os

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from . import knowledge
from .passes import check_mcp_pass, record_mcp_chars, reserve_mcp_call
from .showcase import answer as showcase_answer

_CURRENT_PASS_CODE: ContextVar[str] = ContextVar("automatu_cloud_mcp_pass", default="")
ASYNC_NOTIFY = True   # tests may set False for synchronous SMTP checks


def _is_cloud_mode() -> bool:
    return (os.environ.get("AUTOMATU_MODE") or "local").strip().lower() == "cloud"


def _bearer_from_scope(scope: dict) -> str:
    for raw_k, raw_v in scope.get("headers") or []:
        if raw_k.lower() == b"authorization":
            val = raw_v.decode("latin1").strip()
            if val.lower().startswith("bearer "):
                return val[7:].strip()
    return ""


def _load_canvases_payload() -> tuple[dict, list[dict]]:
    meta = {}
    meta_raw = showcase_answer("_meta")
    if meta_raw:
        meta = json.loads(meta_raw)
    cvs = []
    cv_raw = showcase_answer("canvases")
    if cv_raw:
        cvs = json.loads(cv_raw).get("canvases") or []
    return meta, cvs


def _count_boxes(boxes: list[dict]) -> int:
    total = 0
    for b in boxes or []:
        total += 1 + _count_boxes(b.get("boxes") or [])
    return total


def _build_canvases_text() -> str:
    meta, cvs = _load_canvases_payload()
    if not cvs:
        return "No showcase canvases are loaded right now."
    lines = ["AutomatU Cloud Showcase — high-level project overview (read-only):"]
    made = meta.get("made_at")
    if made:
        lines.append(f"Snapshot: {made}")
    for cv in cvs:
        name = str(cv.get("name") or "").strip()
        totems = cv.get("totems") or []
        repos = [str(r.get("name") or r.get("repo") or "").strip() for r in (cv.get("repos") or [])]
        repos = [r for r in repos if r]
        box_count = 0
        totem_names = []
        for t in totems:
            tname = str(t.get("name") or "").strip()
            if tname:
                totem_names.append(tname)
            box_count += _count_boxes(t.get("boxes") or [])
            for sub in t.get("subs") or []:
                box_count += _count_boxes(sub.get("boxes") or [])
        repo_part = f" | repos: {', '.join(repos)}" if repos else ""
        lines.append(f"- {name} ({len(totems)} totems, {box_count} boxes{repo_part})")
        if totem_names:
            lines.append("  Totems: " + "; ".join(totem_names[:8]))
    lines.append(
        "Use outline(canvas) for section titles or ask(question) for brief cited answers about built work. "
        "Deep backend walkthroughs are covered live with the author."
    )
    return "\n".join(lines)


def _append_box_titles(lines: list[str], boxes: list[dict], indent: str) -> None:
    for b in boxes or []:
        bname = str(b.get("name") or "").strip()
        if bname:
            lines.append(f"{indent}- {bname}")
        _append_box_titles(lines, b.get("boxes") or [], indent + "  ")


def _build_outline_text(canvas: str, totem: str | None = None) -> str:
    _, cvs = _load_canvases_payload()
    want = (canvas or "").strip().lower()
    if not want:
        names = ", ".join(str(c.get("name") or "") for c in cvs if c.get("name")) or "(none)"
        return f"Specify a canvas name. Available showcased canvases: {names}."
    match = next((c for c in cvs if str(c.get("name") or "").strip().lower() == want), None)
    if not match:
        names = ", ".join(str(c.get("name") or "") for c in cvs if c.get("name")) or "(none)"
        return f"Canvas {canvas!r} is not in this showcase. Available: {names}."
    want_totem = (totem or "").strip().lower()
    lines = [f"Outline of {match['name']} (titles only — no inner notes or source code):"]
    totems = match.get("totems") or []
    matched_any = False
    for t in totems:
        tname = str(t.get("name") or "").strip()
        if want_totem and want_totem not in tname.lower():
            continue
        matched_any = True
        lines.append(f"Totem: {tname}")
        _append_box_titles(lines, t.get("boxes") or [], "  ")
        for sub in t.get("subs") or []:
            sname = str(sub.get("name") or "").strip()
            if sname:
                lines.append(f"  Sub-totem: {sname}")
            _append_box_titles(lines, sub.get("boxes") or [], "    ")
    if want_totem and not matched_any:
        avail = ", ".join(str(t.get("name") or "") for t in totems if t.get("name")) or "(none)"
        return f"No totem matching {totem!r} on {match['name']}. Totems: {avail}."
    return "\n".join(lines)


async def _build_ask_text(question: str, canvas: str | None = None) -> str:
    q = (question or "").strip()
    if not q:
        return "Provide a concise question about the author's built work."
    ans = await knowledge.ask(q[:500], "built")
    if ans.get("error"):
        return f"Knowledge Desk could not answer right now: {ans['error']}"
    sentences = list(ans.get("sentences") or [])
    scoped_note = ""
    if canvas and canvas.strip():
        prefix = f"h:{canvas.strip().lower()}/"
        filtered = [s for s in sentences if str(s.get("hex") or "").lower().startswith(prefix)]
        if filtered:
            sentences = filtered
            scoped_note = f" (scoped to {canvas.strip()})"
        else:
            scoped_note = f" (no direct match on {canvas.strip()}; showing closest built work)"
    top = sentences[:3]
    if not top:
        return "Nothing in the showcased built work directly answers that question."
    lines = [f"Cited built-work highlights{scoped_note}:"]
    for s in top:
        tx = str(s.get("text") or "").strip()
        hx = str(s.get("hex") or "").strip()
        if tx:
            lines.append(f'- "{tx}" [{hx}]' if hx else f'- "{tx}"')
    lines.append("For deeper backend internals, ask the author directly.")
    return "\n".join(lines)


def build_cloud_mcp_server() -> MCPServer:
    """Constructs the strictly read-only, 3-tool Showcase MCPServer."""
    mcp = MCPServer(
        name="automatu-showcase",
        instructions=(
            "AutomatU Cloud Showcase (read-only, tightly budgeted). "
            "Exposes only 3 high-level tools — canvases, outline (titles only), and ask "
            "(top 3 cited sentences from built work) — capped at 5 calls and 6,000 chars "
            "per pass (1,500 chars/call). Deeper backend walkthroughs are covered live with the author."
        ),
    )

    @mcp.tool()
    def canvases() -> str:
        """List the showcased project canvases and high-level structure counts."""
        code = _CURRENT_PASS_CODE.get()
        try:
            reserve_mcp_call(code, "canvases")
            raw = _build_canvases_text()
            final_text, _ = record_mcp_chars(code, "canvases", raw, detail="list canvases", async_notify=ASYNC_NOTIFY)
            return final_text
        except ValueError as e:
            raise ToolError(str(e)) from e

    @mcp.tool()
    def outline(canvas: str, totem: str | None = None) -> str:
        """Return totem, sub-totem, and box titles only (no inner notes or source code) for a showcased canvas."""
        code = _CURRENT_PASS_CODE.get()
        try:
            reserve_mcp_call(code, "outline")
            raw = _build_outline_text(canvas, totem=totem)
            detail = f"canvas={canvas}" + (f", totem={totem}" if totem else "")
            final_text, _ = record_mcp_chars(code, "outline", raw, detail=detail, async_notify=ASYNC_NOTIFY)
            return final_text
        except ValueError as e:
            raise ToolError(str(e)) from e

    @mcp.tool()
    async def ask(question: str, canvas: str | None = None) -> str:
        """Ask a high-level question about built work in the showcase; returns up to 3 concise cited sentences."""
        code = _CURRENT_PASS_CODE.get()
        try:
            reserve_mcp_call(code, "ask")
            raw = await _build_ask_text(question, canvas=canvas)
            detail = f"q={question[:140]}" + (f" (canvas={canvas})" if canvas else "")
            final_text, _ = record_mcp_chars(code, "ask", raw, detail=detail, async_notify=ASYNC_NOTIFY)
            return final_text
        except ValueError as e:
            raise ToolError(str(e)) from e

    return mcp


def build_cloud_mcp_subapp():
    """Creates the stateless Streamable HTTP Starlette sub-app for /mcp."""
    server = build_cloud_mcp_server()
    return server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )


class CloudMcpAsgi:
    """Callable ASGI endpoint (class, so Starlette never wraps it in request_response)
    that enforces cloud mode and Authorization: Bearer <pass-code> before delegating
    to the stateless MCP Streamable HTTP sub-app.

    A fresh MCPServer + StreamableHTTPSessionManager is created per lifespan entry
    so repeated FastAPI startups (e.g. across test suites) never hit MCP SDK's
    single-use session-manager limit.
    """

    def __init__(self, subapp=None):
        self.subapp = subapp

    @asynccontextmanager
    async def lifespan(self):
        subapp = build_cloud_mcp_subapp()
        self.subapp = subapp
        try:
            async with subapp.router.lifespan_context(subapp):
                yield
        finally:
            self.subapp = None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        if not _is_cloud_mode():
            res = JSONResponse(
                {"error": "remote Showcase MCP is only available in cloud mode (locally run 'automatu mcp' over stdio)"},
                status_code=404,
            )
            await res(scope, receive, send)
            return
        code = _bearer_from_scope(scope)
        if not code:
            res = JSONResponse(
                {"error": "Authorization: Bearer <pass-code> is required for AutomatU Showcase MCP"},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="automatu-showcase"'},
            )
            await res(scope, receive, send)
            return
        try:
            check_mcp_pass(code)
        except ValueError as e:
            res = JSONResponse(
                {"error": str(e)},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="automatu-showcase"'},
            )
            await res(scope, receive, send)
            return
        subapp = self.subapp
        if subapp is None:
            res = JSONResponse(
                {"error": "Showcase MCP server is starting up; retry in a moment"},
                status_code=503,
            )
            await res(scope, receive, send)
            return
        tok = _CURRENT_PASS_CODE.set(code)
        try:
            await subapp(scope, receive, send)
        finally:
            _CURRENT_PASS_CODE.reset(tok)


@asynccontextmanager
async def cloud_mcp_lifespan(subapp):
    """Enters the MCP Streamable HTTP sub-app lifespan so its session manager
    task group is initialized when FastAPI starts."""
    async with subapp.router.lifespan_context(subapp):
        yield


__all__ = [
    "ASYNC_NOTIFY",
    "CloudMcpAsgi",
    "build_cloud_mcp_server",
    "build_cloud_mcp_subapp",
    "cloud_mcp_lifespan",
]
