"""The map view's server, a FastAPI app: the page in web/, and the newest map
snapshots as JSON. On 127.0.0.1 only. Its API only reads (t-9b8317f00e), but for
what the user does on AutomatU's own page, and only from it: an Interrupt passed
on to a desk (t-5bb672b723), the canvases the user adds and removes (t-4fb5a8ff46), and the desks' workflows and grants the user
arranges, kept in AutomatU's store once the desk accepts them (t-d966145acd); and the agent the user places at a
desk, with its chat (t-e02af0ac56), each also an A2A agent under /a2a/<slug>; with the
watcher on it also makes new maps as the work happens (t-3e56993cc4). The
notices, agents and timeline answers are typed, and their schema is served at
/api/openapi.json for the page and other agents (t-e7dd1752e3).
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import json
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from . import settings
from .cloud_mcp import CloudMcpAsgi
from .maps import latest_map, mapped_repos
from .models import (AgentsAnswer, ArrangementSave, BindAsk, BindChange, CanvasAsk, CanvasChange, NearRepos, KdDeskAnswer, KdDeskChange, KdOverview, DeskRunDetail, DesksAnswer, GrantsSave, InterruptAnswer,
                     InterruptAsk, NoticesAnswer, SaveAnswer, Timeline, DeskAgentAnswer, DeskAgentChoose, DeskAgentItem,
                     DeskAgentSend, DeskAgentView, CiteChange, DesignCopy, DesignMake, DesignRemove, DesignSave, RepoCheck, RepoServers, GroupAdd, GroupClose, GroupCode, GroupMake, GroupPost, GroupRemove)

# The page is packaged as automatu/web; in a checkout it is the web folder beside it (t-5b67732c70).
WEB = next((w for w in (Path(__file__).resolve().parent / "web", Path(__file__).resolve().parent.parent / "web") if w.is_dir()),
           Path(__file__).resolve().parent / "web")
_cloud_mcp = CloudMcpAsgi()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    async with _cloud_mcp.lifespan():
        yield


app = FastAPI(
    title="AutomatU map view",
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=_lifespan,
)


def mode() -> str:
    """'local' on the user's PC (default); 'cloud' on Cloud Run, where pre-built
    maps and cloud desks are served read-only without local git folders, NoteX
    or ACP desk-agent subprocesses (t-0dd4deabe3)."""
    return "cloud" if (os.environ.get("AUTOMATU_MODE") or "local").strip().lower() == "cloud" else "local"


def _local_only(what: str) -> None:
    if mode() == "cloud":
        raise HTTPException(403, f"cloud showcase mode is read-only: cannot {what}")


def _cloud() -> bool:
    return mode() == "cloud"


def _unlocked(request: Request) -> bool:
    """True locally, or in cloud mode when the caller holds an unrevoked
    redeemed pass cookie within its 1-hour session window (t-ffe932fcde,
    t-d7ad38cf69)."""
    if not _cloud():
        return True
    from .passes import COOKIE_NAME, pass_status
    return bool(pass_status(request.cookies.get(COOKIE_NAME), cloud=True).get("unlocked"))


def _showcase_json(kind: str, *parts: str, what: str = "") -> dict:
    from .showcase import answer, key
    try:
        body = answer(key(kind, *parts))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    if body is None:
        raise HTTPException(404, "not in this showcase: " + (what or " ".join((kind, *parts))))
    return json.loads(body)


def _showcase(kind: str, *parts: str, what: str = "") -> Response:
    """In cloud mode the page's reads answer from the showcase the user loaded
    (t-0e91824235): NoteX, git and GitX are not there to ask (t-fb53874e90)."""
    from .showcase import answer, key
    try:
        body = answer(key(kind, *parts))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    if body is None:
        raise HTTPException(404, "not in this showcase: " + (what or " ".join((kind, *parts))))
    return Response(content=body, media_type="application/json")


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "service": "automatu", "mode": mode()}


@app.get("/api/showcase")
def showcase_of(request: Request):
    """What the cloud showcase is of: when it was made, its canvases, and each
    repository's head and map."""
    if not _cloud():
        raise HTTPException(404, "AutomatU on this PC shows its maps live, not a showcase")
    if _unlocked(request):
        return _showcase("_meta", what="no showcase loaded yet: automatu ingest-showcase <file>")
    from .representation import represent_meta
    return represent_meta(_showcase_json("_meta", what="no showcase loaded yet: automatu ingest-showcase <file>"))


@app.get("/api/repos")
def repos(request: Request):
    if _cloud():
        if _unlocked(request):
            return _showcase("repos")
        from .representation import represent_repos
        return represent_repos(_showcase_json("repos"))
    return {"repos": mapped_repos()}


@app.get("/api/map")
def map_of(repo: str, request: Request):
    if _cloud():
        if _unlocked(request):
            return _showcase("code", repo, what="a map of " + repo)
        from .representation import represent_code_view
        return represent_code_view(_showcase_json("code", repo, what="a map of " + repo))
    try:
        m = latest_map(repo)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not m:
        raise HTTPException(404, "no map for this repository yet: automatu align <repo>")
    return m


@app.get("/api/canvases")
def canvases(request: Request, have: str = "") -> dict:
    """The canvases the user added, for the Main map (t-87c7947c95, box 24),
    each with its version; have is the versions the page holds, and a canvas
    still at one comes back as its name and version alone (box 50)."""
    if _cloud():
        if _unlocked(request):
            view = _showcase_json("canvases")
        else:
            from .representation import represent_canvases
            view = represent_canvases(_showcase_json("canvases"))
    else:
        from .views import canvases_view
        view = canvases_view()
    from .views import only_changed
    return only_changed(view, have)


@app.get("/api/canvases/available")
def canvases_available() -> dict:
    """Every canvas NoteX has, each saying whether it is in AutomatU, for the
    Add canvas sheet (box 24, t-4fb5a8ff46)."""
    _local_only("add a canvas")
    from .canvases import listing
    try:
        return listing()
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.post("/api/canvases/add", response_model=CanvasChange)
def canvases_add(ask: CanvasAsk, request: Request) -> dict:
    """The user adds a canvas from CanvasX, through NoteX - from this page only."""
    _own_page(request, "add a canvas")
    _local_only("add a canvas")
    from .canvases import add
    try:
        return add(ask.canvas)
    except (ValueError, RuntimeError) as e:
        return {"canvas": ask.canvas, "changed": False, "problem": str(e)}


@app.post("/api/canvases/remove", response_model=CanvasChange)
def canvases_remove(ask: CanvasAsk, request: Request) -> dict:
    """The user takes a canvas out of AutomatU - from this page only."""
    _own_page(request, "remove a canvas")
    _local_only("remove a canvas")
    from .canvases import remove
    try:
        return remove(ask.canvas)
    except ValueError as e:
        return {"canvas": ask.canvas, "changed": False, "problem": str(e)}


@app.get("/api/bind/repos", response_model=NearRepos)
def bind_repos() -> dict:
    """The git repositories beside the ones AutomatU knows, for a canvas's hex to
    link (box 31)."""
    _local_only("link a repository")
    from .binding import repositories_near
    return {"repos": repositories_near()}


@app.post("/api/bind", response_model=BindChange)
def bind_repo(ask: BindAsk, request: Request) -> dict:
    """The user links a repository to the canvas that plans it, from a canvas's
    hex - from this page only. The same bind as the command line, so its checks
    and its log are the same (t-83634eede9, t-f9d9da8298)."""
    _own_page(request, "link a repository")
    _local_only("link a repository")
    from . import binding
    from .sources import canvas as canvas_source
    try:
        r = binding.bind(ask.repo, ask.canvas, totem=ask.totem, replace=ask.replace, plan=ask.plan,
                         check=lambda name: canvas_source.read_canvas_script(name))
    except (ValueError, RuntimeError) as e:
        return {"repo": ask.repo, "canvas": ask.canvas, "totem": ask.totem, "plan": ask.plan, "changed": False, "problem": str(e)}
    return {"repo": r["repo"], "canvas": r["canvas"], "totem": r["totem"], "plan": r.get("plan"), "changed": r["changed"],
            "was": r.get("was")}


def _added(canvas: str) -> None:
    from .canvases import is_added
    if not is_added(canvas):
        raise HTTPException(404, "not a canvas in AutomatU")


@app.get("/api/canvas-image")
def canvas_image_of(canvas: str, id: str) -> Response:
    """One image on an added canvas, read where File Fabric keeps it (t-94fa849705).
    Only canvases in AutomatU serve images (t-8a3b5b9f93)."""
    if _cloud():
        raise HTTPException(404, "not in this showcase: images stay in File Fabric's folder")
    from .sources.canvas import canvas_image
    _added(canvas)
    try:
        got = canvas_image(canvas, id)
    except (OSError, ValueError, RuntimeError) as e:
        raise HTTPException(404, str(e))
    if not got:
        raise HTTPException(404, "no image with that id on this canvas")
    return Response(content=got[0], media_type=got[1])


@app.get("/api/relations")
def relations_of(canvas: str, request: Request):
    """Which boxes on an added canvas are related, and why (t-5d0347338f)."""
    if _cloud():
        if _unlocked(request):
            return _showcase("relations", canvas, what="the relations of " + canvas)
        from .representation import represent_relations
        return represent_relations(_showcase_json("relations", canvas, what="the relations of " + canvas))
    from .relations import relations
    _added(canvas)
    try:
        return relations(canvas)
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.get("/api/region-thoughts")
def region_thoughts(repo: str, region: str, request: Request):
    """One code region's thoughts as a graph (t-b2c1b5bfcc)."""
    if _cloud():
        if _unlocked(request):
            return _showcase("region-thoughts", repo, region, what="the thoughts of " + region)
        from .representation import represent_code_view, represent_region_thoughts
        raw_code = _showcase_json("code", repo, what="a map of " + repo)
        rep_code = represent_code_view(raw_code)
        rep_net = represent_region_thoughts(repo, region, rep_code)
        if not rep_net:
            raise HTTPException(404, "not in this showcase: the thoughts of " + region)
        return rep_net
    from .binding import all_bindings
    from .thoughtnet import region_net
    from .views import _repo
    if repo not in {b["repo"] for b in all_bindings()}:
        raise HTTPException(404, "not a repository bound to a canvas")
    try:
        net = region_net(_repo(repo), region)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not net:
        raise HTTPException(404, "no such code region at HEAD")
    return net


@app.get("/api/code")
def code(repo: str, request: Request, run: int | None = None):
    """A repository's newest map - or, with run, an earlier one - with what the
    traffic search reads, for the Code map."""
    if _cloud():
        unlocked = _unlocked(request)
        if unlocked:
            got = _showcase("code", repo, what="a map of " + repo)
            if run is None:
                return got
            newest = json.loads(got.body)
            if newest["run"]["id"] == run:
                return got
            from .showcase import past_view
            part = _showcase("code-at", repo, str(run), what=f"map {run} of {repo}")
            return past_view(json.loads(part.body), newest)
        from .representation import represent_code_view
        newest_raw = _showcase_json("code", repo, what="a map of " + repo)
        if run is None or newest_raw.get("run", {}).get("id") == run:
            return represent_code_view(newest_raw)
        from .showcase import past_view
        part_raw = _showcase_json("code-at", repo, str(run), what=f"map {run} of {repo}")
        return represent_code_view(past_view(part_raw, newest_raw), ref=newest_raw)
    from .views import code_view
    try:
        v = code_view(repo, run)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not v:
        raise HTTPException(404, "no map for this repository yet: automatu align <repo>")
    return v


def _bound(repo: str) -> None:
    from .binding import all_bindings
    if repo not in {b["repo"] for b in all_bindings()}:
        raise HTTPException(404, "not a repository bound to a canvas")


@app.get("/api/timeline", response_model=Timeline)
def timeline_of(repo: str, request: Request):
    """A bound repository in time: its phases, plan versions, commits, thoughts
    and maps, and the boxes whose code moved on while their words did not
    (t-25f10ce5fd, t-e8ed35d743)."""
    if _cloud():
        if _unlocked(request):
            return _showcase("timeline", repo, what="the timeline of " + repo)
        from .representation import represent_timeline
        tl_raw = _showcase_json("timeline", repo, what="the timeline of " + repo)
        from .showcase import answer, key
        code_body = answer(key("code", repo))
        newest_raw = json.loads(code_body) if code_body else None
        return represent_timeline(tl_raw, newest_raw=newest_raw)
    from .timeline import timeline
    _bound(repo)
    try:
        return timeline(repo)
    except (RuntimeError, ValueError) as e:
        raise HTTPException(503, str(e))


@app.get("/api/plan-at")
def plan_at_of(repo: str, when: str, request: Request):
    """The plan as it stood at a moment, and what the version before it said."""
    if _cloud():
        if _unlocked(request):
            return _showcase("plan-at", repo, when, what=f"the plan of {repo} at {when} - only the timeline's plan versions are")
        from .representation import represent_plan_at
        return represent_plan_at(_showcase_json("plan-at", repo, when, what=f"the plan of {repo} at {when} - only the timeline's plan versions are"))
    from .timeline import plan_at
    _bound(repo)
    try:
        return plan_at(repo, when)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.get("/api/notices", response_model=NoticesAnswer)
def notices_of(request: Request, repo: str | None = None):
    """The boxes the code has moved past, work in progress, and the newest
    closed notices, for the bell (t-026702a111). Closing is an agent's
    command, never this API (t-9b8317f00e)."""
    if _cloud():
        if _unlocked(request):
            return _showcase("notices")
        from .representation import represent_notices
        return represent_notices(_showcase_json("notices"))
    from .notices import notices
    return notices(repo)


@app.get("/api/agents", response_model=AgentsAnswer)
def agents_of(request: Request):
    """The agents that answer for each repository, for the Agents button (t-268908a2b1)."""
    if _cloud():
        if _unlocked(request):
            return _showcase("agents")
        from .representation import represent_agents
        return represent_agents(_showcase_json("agents"))
    from .notices import agents
    return {"agents": agents()}


@app.get("/api/desks", response_model=DesksAnswer)
async def desks_of(request: Request) -> dict:
    """Each Work Desks desk as its Agent Card, with the job and step it is on
    and what waits on the user, for the Agents tab (box 22, t-2b6d9b3541)."""
    if _cloud() and not _unlocked(request):
        from .representation import represent_desks
        return represent_desks()
    from .desks import desks
    return {"desks": await desks()}


@app.get("/api/desks/run", response_model=DeskRunDetail)
async def desk_run(desk: str, task: str, request: Request) -> dict:
    """One run of a desk, step by step, for the run view (box 21, t-2ddbfdabb6)."""
    if _cloud() and not _unlocked(request):
        raise HTTPException(404, "enter a pass code to inspect desk runs")
    from .desks import run
    r = await run(desk, task)
    if r is None:
        raise HTTPException(404, "no such run at a desk AutomatU lists")
    return r


@app.post("/api/desks/interrupt", response_model=InterruptAnswer)
async def interrupt_desk(ask: InterruptAsk, request: Request) -> dict:
    """The user's Interrupt button (box 23, t-5bb672b723): passed on to the
    desk, nothing decided here. Only AutomatU's own page may send it - a
    browser names the page a request comes from, and no other page is this."""
    _own_page(request, "interrupt an agent")
    _local_only("interrupt an agent")
    from .desks import interrupt
    return await interrupt(ask.desk, ask.task)


def _own_page(request: Request, what: str) -> None:
    """A call that changes something is taken only from AutomatU's own page:
    a browser names the page a request comes from, and no other page is this.
    On Cloud Run behind a TLS proxy, AUTOMATU_PUBLIC_URL is also trusted (t-0dd4deabe3)."""
    origin = (request.headers.get("origin") or "").rstrip("/")
    host = request.headers.get("host", "")
    allowed = {f"http://{host}", f"https://{host}"}
    pub = (os.environ.get("AUTOMATU_PUBLIC_URL") or "").strip().rstrip("/")
    if pub:
        allowed.add(pub)
    if not origin or origin not in allowed:
        raise HTTPException(403, f"only AutomatU's own page may {what}")


# ------------------------------------------------------------ the Knowledge Desk tab (box 25, t-8551b11d21)

@app.get("/api/kd", response_model=KdOverview)
async def kd_overview(request: Request) -> dict:
    """The desks the user created with who sits at each, every tracked box, and
    what Knowledge Desk has indexed - read with AutomatU's token."""
    if _cloud() and not _unlocked(request):
        from .representation import represent_kd_overview
        from .showcase import answer
        meta_body = answer("_meta")
        canvases = (json.loads(meta_body).get("canvases") if meta_body else None) or ["AutomatU", "Work Desks"]
        return represent_kd_overview(canvases)
    from .knowledge import overview
    return await overview()


@app.post("/api/kd/desks/{action}", response_model=KdDeskAnswer)
async def kd_desk_change(action: str, ask: KdDeskChange, request: Request) -> dict:
    """The user creates, changes or removes a desk - passed on to Knowledge
    Desk, which checks it; only from AutomatU's own page (t-d41a20184d)."""
    _own_page(request, "create, change or remove a desk")
    _local_only("create, change or remove a desk")
    from .knowledge import change_desk
    return await change_desk(action, ask.model_dump(exclude_none=True))


@app.get("/api/kd/flows")
async def kd_flows(desk: str, request: Request) -> dict:
    """A created desk's flows, steps, rules and runs, from Knowledge Desk (K5)."""
    if _cloud() and not _unlocked(request):
        from .representation import represent_kd_flows
        return represent_kd_flows(desk)
    from .knowledge import flows
    return await flows(desk)


@app.post("/api/kd/flows/save")
async def kd_flow_save(request: Request) -> dict:
    """The user saves a desk's flow - passed on to Knowledge Desk; only from AutomatU's own page."""
    _own_page(request, "save a flow")
    _local_only("save a flow")
    from .knowledge import save_flow
    b = await request.json()
    return await save_flow({"desk": str(b.get("desk") or ""), "name": str(b.get("name") or ""),
                            "steps": list(b.get("steps") or []), "note": str(b.get("note") or "")})


@app.post("/api/kd/runs/answer")
async def kd_run_answer(request: Request) -> dict:
    """The user's yes or no at a flow's stop - passed on; only from AutomatU's own page."""
    _own_page(request, "answer a flow's stop")
    _local_only("answer a flow's stop")
    from .knowledge import answer_run
    b = await request.json()
    return await answer_run(str(b.get("run") or ""), bool(b.get("yes")))


@app.get("/api/pass")
def pass_of(request: Request) -> dict:
    """Whether a demo pass is needed (in cloud showcase mode) and how many live
    runs remain on this browser's redeemed pass (box 34, t-e19876826c)."""
    from .passes import COOKIE_NAME, pass_status
    return pass_status(request.cookies.get(COOKIE_NAME), cloud=_cloud())


@app.post("/api/pass/redeem")
async def pass_redeem(request: Request, response: Response) -> dict:
    """Redeems a one-time demo pass code from the Ask section or ?pass=CODE,
    sets an HttpOnly session cookie, and sends the user an email alert
    (box 34, t-e19876826c)."""
    _own_page(request, "redeem a demo pass")
    from .passes import COOKIE_NAME, redeem_pass
    try:
        body = await request.json()
    except Exception:
        body = {}
    code = str((body or {}).get("code") or "")
    try:
        status, token = redeem_pass(code, request.cookies.get(COOKIE_NAME))
    except ValueError as e:
        return {"ok": False, "required": _cloud(), "active": False, "error": str(e)}
    is_https = (
        request.url.scheme == "https"
        or (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower() == "https"
    )
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=7 * 24 * 3600,
        path="/",
    )
    return status


@app.get("/api/kd/ask")
async def kd_ask(q: str, request: Request, only: str | None = "built") -> dict:
    """A question from the Ask section, put to Knowledge Desk over A2A: its
    cited sentences back, built work only unless the user turns that off.
    In cloud showcase mode, running a live query requires a redeemed demo pass
    with remaining runs (t-e19876826c, t-b4091b773e)."""
    q = (q or "").strip()
    if not q:
        return {"error": "ask a question"}
    scope = "built" if only == "built" else None
    pass_info = None
      # Read-only hexagon maps stay open to everyone; live queries require a pass in cloud mode.
    if _cloud():
        from .passes import COOKIE_NAME, consume_run, pass_status
        tok = request.cookies.get(COOKIE_NAME)
        try:
            pass_info = consume_run(tok, q, scope)
        except ValueError as e:
            return {"error": str(e), "need_pass": True, "pass": pass_status(tok, cloud=True)}
    from .knowledge import ask
    ans = await ask(q, scope)
    if pass_info is not None:
        ans = {**ans, "pass": pass_info}
    return ans


@app.get("/api/kd/monitoring")
async def kd_monitoring(request: Request, desk: str | None = None) -> dict:
    """Each agent's traced calls at a desk, and the A2A tasks between desks (K6)."""
    if _cloud() and not _unlocked(request):
        from .representation import represent_kd_monitoring
        return represent_kd_monitoring()
    from .knowledge import monitoring
    return await monitoring(desk)


# ------------------------------------------------------------ the desks' workflows (box 20, t-d966145acd)

@app.get("/api/workflows")
async def workflows_of(desk: str, request: Request) -> dict:
    """What the Workflows editor needs for a desk: its steps, jobs, rules and
    grants, what the user arranged for it, and every version before."""
    if _cloud() and not _unlocked(request):
        raise HTTPException(409, "enter a pass code to inspect hosted desk workflows")
    from .workflows import DeskError, of
    try:
        return await of(desk)
    except DeskError as e:
        raise HTTPException(409, str(e))


@app.post("/api/workflows/save", response_model=SaveAnswer)
async def workflows_save(ask: ArrangementSave, request: Request) -> dict:
    _own_page(request, "save a workflow")
    _local_only("save a workflow")
    from .workflows import DeskError, save
    try:
        return await save(ask.desk, ask.job, ask.steps, ask.note)
    except DeskError as e:
        return {"saved": False, "problems": [str(e)]}


@app.post("/api/workflows/grants", response_model=SaveAnswer)
async def workflows_grants(ask: GrantsSave, request: Request) -> dict:
    _own_page(request, "change what a desk may do")
    _local_only("change what a desk may do")
    from .workflows import DeskError, save_grants
    try:
        return await save_grants(ask.desk, ask.writes, ask.asks)
    except DeskError as e:
        return {"saved": False, "problems": [str(e)]}


@app.get("/api/arrangements/current")
def arrangements_current(desk: str, request: Request) -> dict:
    """What a desk reads at the start of each run: the newest arrangement of
    each of its jobs, and its newest grants (Work Desks box 14)."""
    if _cloud() and not _unlocked(request):
        return {"desk": desk, "jobs": {}, "grants": None}
    from .workflows import current
    return current(desk)


# ------------------------------------------------------------ agents in AutomatU, one at each desk (box 30, t-e02af0ac56)

_desks_read: tuple[float, dict] | None = None


def _desk_of(canvas: str) -> dict | None:
    """The desk whose Main canvas this is, as Knowledge Desk serves it - or
    none, when it is not one or Knowledge Desk cannot say. What Knowledge Desk
    said is kept a few seconds, as the chat is read again every moment."""
    import asyncio
    import time
    from .knowledge import overview
    global _desks_read
    if _desks_read and time.monotonic() - _desks_read[0] < 5:
        ov = _desks_read[1]
    else:
        try:
            ov = asyncio.run(overview())
        except Exception:
            return None
        _desks_read = (time.monotonic(), ov)
    d = next((d for d in ov.get("desks") or [] if d.get("main_canvas") == canvas), None)
    return None if d is None else {"slug": d.get("slug") or "", "name": d.get("name") or "", "role": d.get("role") or "",
                                   "main_canvas": canvas, "attached": list(d.get("attached") or []),
                                   "owner": d.get("owner") or ""}


def _desk_agent(canvas: str):
    """The desk of this canvas, and AutomatU's agents; the desk as it was when
    its agent was chosen, when Knowledge Desk cannot say now."""
    from .desk_agents import MANAGER, chosen
    from .store import db
    desk = _desk_of(canvas)
    if desk is None:
        r = db().execute("SELECT desk FROM desk_agent WHERE canvas=%s AND detached_at IS NULL", (canvas,)).fetchone()
        rec = chosen(r[0]) if r else None
        if rec is None:
            raise HTTPException(404, "this canvas is no desk's Main canvas")
        desk = {"slug": rec["desk"], "name": rec["name"], "main_canvas": canvas}
    return desk, MANAGER


@app.get("/api/desk-agents", response_model=DeskAgentView)
def desk_agent_view(canvas: str, request: Request) -> dict:
    """What the Agents button on a canvas's hex opens: the agent placed at the
    desk whose Main canvas it is - or the choice of one - and the desk's chat."""
    if mode() == "cloud":
        from . import cloud_agent
        return cloud_agent.view(request.cookies.get(cloud_agent.COOKIE_NAME), canvas)
    from .desk_agents import ELSEWHERE, MANAGER, messages, missing, models, said_by
    if missing():
        return {"canvas": canvas, "note": missing()}
    if not MANAGER.holds():
        return {"canvas": canvas, "note": ELSEWHERE}
    try:
        desk, m = _desk_agent(canvas)
    except HTTPException:
        return {"canvas": canvas, "note": "This canvas is no desk's Main canvas. Create a desk for it in the "
                                          "Knowledge Desk tab, and an agent can be placed at it here."}
    m.refresh(desk)
    from .binding import all_bindings
    repo = next((b["repo"] for b in all_bindings() if b["canvas"] == canvas), "")
    names = {s: a.desk["name"] for s, a in m.agents.items()} | {desk["slug"]: desk["name"]}
    msgs = [{**x, "by": said_by(x["who"], names)} for x in messages(desk["slug"])]
    return {"canvas": canvas, "desk": desk, "agent": m.now(desk["slug"]), "messages": msgs,
            "models": models(), "folder": repo}


def _taken(fn, *args):
    try:
        return fn(*args)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/api/desk-agents/choose", response_model=DeskAgentView)
def desk_agent_choose(ask: DeskAgentChoose, request: Request) -> dict:
    """The user places an agent at the desk: agy or Claude locally, or the
    read-only Vertex AI Gemini Flash showcase agent in cloud mode (t-ae91ac2916)."""
    _own_page(request, "place an agent at a desk")
    if _cloud():
        from . import cloud_agent
        try:
            return cloud_agent.choose(
                request.cookies.get(cloud_agent.COOKIE_NAME),
                ask.canvas,
                ask.agent,
                ask.model,
            )
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(409, str(e))
    desk = _desk_of(ask.canvas)
    if desk is None:
        raise HTTPException(409, "Knowledge Desk does not say this canvas is a desk's Main canvas")
    from .desk_agents import MANAGER
    _taken(MANAGER.choose, desk, ask.agent, ask.model, ask.folder)
    return desk_agent_view(ask.canvas, request)


@app.post("/api/desk-agents/send", response_model=DeskAgentView)
async def desk_agent_send(ask: DeskAgentSend, request: Request) -> dict:
    """The user's message to the desk's agent: worked on now, or queued locally;
    or answered via Vertex AI Gemini Flash (adk-desk) with 3-question cap in cloud mode."""
    _own_page(request, "give an agent work")
    if _cloud():
        from . import cloud_agent
        try:
            return await cloud_agent.send(
                request.cookies.get(cloud_agent.COOKIE_NAME),
                ask.canvas,
                ask.text,
            )
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(409, str(e))
    def _local_send() -> dict:
        desk, m = _desk_agent(ask.canvas)
        _taken(m.give, desk["slug"], "user", ask.text)
        return desk_agent_view(ask.canvas, request)
    return await run_in_threadpool(_local_send)


@app.post("/api/desk-agents/answer", response_model=DeskAgentView)
def desk_agent_answer(ask: DeskAgentAnswer, request: Request) -> dict:
    """The user's yes or no to a permission the agent asked for in the chat."""
    _own_page(request, "answer an agent")
    _local_only("answer an agent")
    desk, m = _desk_agent(ask.canvas)
    if not m.answer(desk["slug"], ask.ask, ask.allow):
        raise HTTPException(409, "the agent is not waiting on that")
    return desk_agent_view(ask.canvas, request)


@app.post("/api/desk-agents/take-back", response_model=DeskAgentView)
def desk_agent_take_back(ask: DeskAgentItem, request: Request) -> dict:
    _own_page(request, "take a message back")
    _local_only("take a message back")
    desk, m = _desk_agent(ask.canvas)
    if ask.item is None or not m.take_back(desk["slug"], ask.item):
        raise HTTPException(409, "that message is not waiting in the queue")
    return desk_agent_view(ask.canvas, request)


@app.post("/api/desk-agents/stop", response_model=DeskAgentView)
def desk_agent_stop(ask: DeskAgentItem, request: Request) -> dict:
    _own_page(request, "stop an agent")
    _local_only("stop an agent")
    desk, m = _desk_agent(ask.canvas)
    m.stop(desk["slug"])
    return desk_agent_view(ask.canvas, request)


@app.post("/api/desk-agents/detach", response_model=DeskAgentView)
def desk_agent_detach(ask: DeskAgentItem, request: Request) -> dict:
    """The user takes the agent off the desk: its process goes, with what it started."""
    _own_page(request, "detach an agent")
    if _cloud():
        from . import cloud_agent
        try:
            return cloud_agent.detach(request.cookies.get(cloud_agent.COOKIE_NAME), ask.canvas)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(409, str(e))
    desk, m = _desk_agent(ask.canvas)
    if not m.detach(desk["slug"]):
        raise HTTPException(409, "no agent is at this desk")
    return desk_agent_view(ask.canvas, request)


@app.get("/api/desk-agents/cards")
def desk_agent_cards(request: Request) -> dict:
    """The agents placed at desks, for Work Desks to list beside its own: each
    an A2A agent at /a2a/<slug>, its card at /a2a/<slug>/.well-known/agent-card.json."""
    if _cloud():
        from . import cloud_agent
        return {"agents": cloud_agent.placed_cards(request.cookies.get(cloud_agent.COOKIE_NAME))}
    from .desk_agents import MANAGER
    return {"agents": MANAGER.cards()}


# ------------------------------------------------------------- chat groups (box 41)

@app.get("/api/groups")
def groups_view() -> dict:
    """The builders' chat groups, kept by Work Desks: every group with its
    members and its motives, open first, each with its messages.
    In cloud mode, returns a static read-only mock showcase chat so real
    builder groups stay private (t-38a907e827)."""
    if mode() == "cloud":
        from .representation import represent_groups
        return represent_groups()
    from . import groups
    return groups.overview()


def _group_act(request: Request, what: str, fn, *args) -> dict:
    """A change to a group, the user's own act: only from AutomatU's own page,
    and answered with the groups as they are now, and what was done or why not."""
    _own_page(request, what)
    _local_only(what)
    from . import groups
    if groups.missing():
        raise HTTPException(409, groups.missing())
    try:
        done, problem = fn(*args), ""
    except ValueError as e:
        done, problem = None, str(e)
    return {**groups.overview(), "done": done, "problem": problem}


@app.post("/api/groups/make")
def groups_make(ask: GroupMake, request: Request) -> dict:
    from . import groups
    return _group_act(request, "make a group", groups.make, ask.name, ask.members, ask.codes or None)


@app.post("/api/groups/add")
def groups_add(ask: GroupAdd, request: Request) -> dict:
    from . import groups
    return _group_act(request, "add a member to a group", groups.add, ask.group, ask.members, ask.codes or None)


@app.post("/api/groups/code")
def groups_code(ask: GroupCode, request: Request) -> dict:
    from . import groups
    return _group_act(request, "set a builder's code", groups.set_code, ask.name, ask.code, ask.group)


@app.post("/api/groups/remove")
def groups_remove(ask: GroupRemove, request: Request) -> dict:
    from . import groups
    return _group_act(request, "remove a member from a group", groups.remove, ask.group, ask.name)


@app.post("/api/groups/post")
def groups_post(ask: GroupPost, request: Request) -> dict:
    from . import groups
    return _group_act(request, "post in a group", groups.post, ask.group, ask.text, ask.kind, ask.to, ask.motive)


@app.post("/api/groups/close")
def groups_close(ask: GroupClose, request: Request) -> dict:
    from . import groups
    return _group_act(request, "close a motive", groups.close, ask.group, ask.motive, ask.conclusion)


@app.middleware("http")
async def no_cache(request, call_next):
    res = await call_next(request)
    res.headers["cache-control"] = "no-cache"
    res.headers["x-content-type-options"] = "nosniff"
    return res


from .desk_agents import A2AMount  # noqa: E402

# ------------------------------------------------------------- the Build Planner (box 45, t-4350e5719a)

@app.get("/api/planner")
def planner_view() -> dict:
    """The cards, and the user's designs by name. On this PC only (t-0ead826462)."""
    _local_only("open the Build Planner")
    from . import planner
    return {"cards": [{**c.model_dump(), "path": planner.path_of(c)} for c in planner.cards()], "designs": planner.designs()}


@app.get("/api/planner/design")
def planner_design(id: int) -> dict:
    _local_only("open the Build Planner")
    from . import planner
    try:
        return planner.design(id)
    except ValueError as e:
        raise HTTPException(404, str(e))


def _planner_act(request: Request, what: str, fn, *args) -> dict:
    """A change to a design, the user's own act: only from AutomatU's own page."""
    _own_page(request, what)
    _local_only(what)
    from . import planner
    try:
        return {"design": fn(planner, *args), "problem": "", "stale": False}
    except planner.Stale as e:
        return {"design": None, "problem": str(e), "stale": True}
    except (ValueError, RuntimeError) as e:   # RuntimeError: NoteX is off, so a box cannot be looked up
        return {"design": None, "problem": str(e), "stale": False}


@app.post("/api/planner/make")
def planner_make(ask: DesignMake, request: Request) -> dict:
    return _planner_act(request, "make a design", lambda p: p.make(ask.name))


@app.post("/api/planner/save")
def planner_save(ask: DesignSave, request: Request) -> dict:
    return _planner_act(request, "change a design", lambda p: p.save(ask.id, ask.rev, ask.name, ask.cards, ask.lines, ask.regions, ask.kinds, ask.flows, ask.back, ask.tunnels, ask.groups))


@app.post("/api/planner/copy")
def planner_copy(ask: DesignCopy, request: Request) -> dict:
    return _planner_act(request, "duplicate a design", lambda p: p.copy(ask.id, ask.name))


@app.post("/api/planner/remove")
def planner_remove(ask: DesignRemove, request: Request) -> dict:
    return _planner_act(request, "remove a design", lambda p: p.remove(ask.id))


@app.post("/api/planner/cite")
def planner_cite(ask: CiteChange, request: Request) -> dict:
    from . import cites
    return _planner_act(request, "cite a plan box", lambda _: cites.cite_one(ask.id, ask.card, ask.add, ask.remove))


@app.get("/api/planner/cites")
def planner_cites(id: int = 0) -> dict:
    """What agents may have changed since the page read it: what each card of the open design cites now, its
    revision, which goes up when an agent draws in it (t-8f50f980c2), and the list of designs."""
    _local_only("read a design")
    from . import cites, planner
    try:
        d = planner.design(id) if id else {"cards": [], "rev": 0}
        return {"cards": cites.cited(d), "rev": d["rev"], "designs": planner.designs()}
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get("/api/planner/boxes")
def planner_boxes() -> dict:
    """The plan boxes a card can cite, with why there are none when NoteX cannot be asked."""
    _local_only("read the canvases")
    from . import cites
    try:
        return {"boxes": [b.model_dump() for b in cites.citable()], "problem": ""}
    except RuntimeError as e:
        return {"boxes": [], "problem": str(e)}


@app.get("/api/planner/repos")
def planner_repos() -> dict:
    """The repositories the Build Planner lists; each is read on its own (t-4701caf95e)."""
    _local_only("read repositories")
    from . import repotools
    return {"repos": repotools.repos()}


@app.get("/api/planner/repo", response_model=RepoServers)
def planner_repo(repo: str) -> dict:
    """What a repository's code offers over MCP and A2A. Runs nothing (t-44d9a62fb5)."""
    _local_only("read repositories")
    from . import repotools
    try:
        return {"servers": repotools.read(repo)}
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/planner/repo/check", response_model=RepoServers)
def planner_repo_check(ask: RepoCheck, request: Request) -> dict:
    """Starts an MCP server the user set up in Claude and asks it for its tools (t-672a7d5a84)."""
    _own_page(request, "check an MCP server")
    _local_only("check an MCP server")
    from . import repotools
    try:
        return {"servers": repotools.check(ask.repo, ask.file)}
    except ValueError as e:
        raise HTTPException(404, str(e))


_stops: dict = {"token": "", "server": None}


@app.post("/api/stop", include_in_schema=False)
def stop_here(request: Request) -> dict:
    """AutomatU ends as Ctrl+C ends it, for automatu stop. Taken only with the
    word this run left in AutomatU's own folder, which no web page can read."""
    _local_only("stop AutomatU")
    if not _stops["token"] or not secrets.compare_digest(request.headers.get("x-automatu-stop", ""), _stops["token"]):
        raise HTTPException(403, "only a program on this PC that can read AutomatU's own folder may stop it")
    _stops["server"].should_exit = True
    return {"stopping": True}


# Remote Showcase MCP (cloud mode, pass-gated Streamable HTTP, t-1c7ca5ec95) MUST sit before StaticFiles("/").
app.router.routes.append(Route("/mcp", endpoint=_cloud_mcp, methods=["GET", "POST", "DELETE"]))
app.mount("/a2a", A2AMount(), name="a2a")
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")


def _restore_agents() -> None:
    """The agents placed at desks before AutomatU last stopped, placed again -
    by the one AutomatU that runs them (t-9ac895056e)."""
    import asyncio
    import threading
    try:
        from .desk_agents import MANAGER, models
        from .knowledge import overview

        def read() -> list[dict] | None:
            try:
                ds = asyncio.run(overview()).get("desks") or []
            except Exception:
                return None
            return [{"slug": d.get("slug") or "", "name": d.get("name") or "", "role": d.get("role") or "",
                     "main_canvas": d.get("main_canvas") or "", "attached": list(d.get("attached") or []),
                     "owner": d.get("owner") or ""} for d in ds]
        threading.Thread(target=models, name="agy-models", daemon=True).start()   # read once, before anyone asks
        desks = read()
        MANAGER.restore(desks or [])
        if desks is None and MANAGER.agents:
            # Knowledge Desk not answering yet: the agents were placed from
            # AutomatU's record alone; their roles follow once it answers.
            def later():
                import time
                for _ in range(120):
                    time.sleep(15)
                    got = read()
                    if got is not None:
                        for d in got:
                            MANAGER.refresh(d)
                        return
            threading.Thread(target=later, name="desk-roles", daemon=True).start()
    except Exception as e:          # the store or Work Desks missing: no agents, said on their hexes
        print(f"desk agents not restored: {type(e).__name__}: {e}")


def serve(port: int = 7790, watch: bool = True, every: float = 4.0) -> None:
    import uvicorn
    env_port = (os.environ.get("PORT") or os.environ.get("AUTOMATU_PORT") or "").strip()
    if port == 7790 and env_port.isdigit():
        port = int(env_port)
    is_cloud = mode() == "cloud"
    host = (os.environ.get("AUTOMATU_HOST") or ("0.0.0.0" if is_cloud else "127.0.0.1")).strip()
    watcher = None
    if watch and not is_cloud:
        # The live map: new maps are made as the work happens (t-5b98c27370).
        from .watch import Watcher
        watcher = Watcher(every=every)
        watcher.start()
    from . import desk_agents
    desk_agents.PORT = port
    if not is_cloud:
        _restore_agents()
    word = None

    class Server(uvicorn.Server):
        async def startup(self, sockets=None) -> None:
            await super().startup(sockets=sockets)
            nonlocal word
            if self.started and not is_cloud:      # only once the port is its own: another AutomatU there keeps its word
                from .servers import stop_file
                _stops.update(token=secrets.token_hex(24), server=self)
                word = stop_file(port)
                settings.put(word, json.dumps({"pid": os.getpid(), "token": _stops["token"]}))

    # A question still being answered as it ends is given 5 seconds.
    server = Server(uvicorn.Config(app, host=host, port=port, log_level="warning", timeout_graceful_shutdown=5))
    try:
        server.run()
        if not server.started:       # its port is taken, or it failed as it loaded: said in the log
            raise RuntimeError(f"the map view did not start on port {port}")
    except KeyboardInterrupt:
        pass
    finally:
        _stops.update(token="", server=None)
        if word:
            word.unlink(missing_ok=True)
        # Closing AutomatU takes every desk's agent off, with what it started (t-232d5f3a9a).
        desk_agents.MANAGER.close_all()
        if watcher:
            watcher.stop()
