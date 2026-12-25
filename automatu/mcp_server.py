"""AutomatU's MCP server (t-5fece0836c): agents in the Claude app, in Gemini's
agy, or anywhere MCP is spoken, ask AutomatU for context on the same shared,
arranged memory. Over stdio; started with `automatu mcp`.

Every tool but two only reads (t-ae4cb0d0a9): AutomatU answers, and the agent
writes what it decides through NoteX and GitX itself. The two write AutomatU's
own data: cite the plan boxes a design's cards stand for (t-08467bdbe1), and
draw the designs made for agents (t-5890e05c4c). The work is in context.py,
planner.py, cites.py and drawing.py; this file only names the tools and says
what each is for.
"""
from __future__ import annotations

import functools
import threading

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import cites as citing, context, drawing, localdb, planner, settings
from .models import AgentsAnswer, BoxContext, CanvasesAnswer, CardCites, CardsAnswer, CiteAnswer, DesignAnswer, DrawAnswer, DrawCard, DrawFlow, DrawLine, DrawRegion, DrawTunnel, FindAnswer, NoticesAnswer, OutlineAnswer, ShelfAnswer, SinceAnswer
from .store import migrate


_ready = threading.Lock()
_migrated = False


def _store_ready() -> None:
    """The store is reached on the first question, not at start: a server that
    exited while its database was still starting showed agents only 'Connection
    closed'. Until the database answers, each question says how to start it."""
    global _migrated
    with _ready:
        if not _migrated:
            if (settings.home() / "update.json").is_file():
                from .update import interrupted
                if interrupted():
                    raise RuntimeError("AutomatU's own update was interrupted. Tell the user to type automatu in a terminal: that puts everything back as it was.")
            migrate()
            _migrated = True


def said(fn):
    """A request AutomatU cannot answer - an unknown box or repository, NoteX
    or the database not running - comes back to the agent in words, not as a
    bare error."""
    @functools.wraps(fn)
    def run(*a, **k):
        try:
            _store_ready()
            return fn(*a, **k)
        except (ValueError, RuntimeError) as e:
            raise ToolError(str(e)) from None
    return run


READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
CITES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)
DRAWS = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False)   # it can remove cards agents drew

server = MCPServer(
    name="automatu",
    instructions=(
        "AutomatU arranges a project's plan (File Fabric canvases through NoteX), its code, commits and decisions "
        "(through GitX) and what changed in time, and tells which plan boxes the code has moved past. Ask it for "
        "context before planning or changing a box: outline (a canvas's boxes with when each last changed, no words - "
        "start here to find a box, then open only that one), box (one box's words, code stacked "
        "under it, related boxes, decisions; words_only for just its words), find (boxes about a subject), since (what changed since a time "
        "or a map), shelf (every box of a canvas with everything under it - large), canvases (the canvases the user added - the only "
        "ones AutomatU answers about), agents (who answers for what), cards (parts of the user's built projects, to reuse before designing "
        "one again), design (a design the user made from them in the Build Planner), cite (the plan boxes a design's cards stand for - only when the user asks), draw (cards, lines, regions, tunnels and flows in a design made for agents - only when the user asks). The rest only read: write the canvas yourself through NoteX, and record "
        "decisions yourself through GitX."),
)


@server.tool(annotations=READ_ONLY)
@said
def notices(repo: str | None = None, agent: str | None = None) -> NoticesAnswer:
    """The plan boxes the code has moved past, work in progress, and the newest closed notices.
    repo: a bound repository's folder name or path; agent: an agent's name, for the repositories it answers for.
    Neither: every bound repository."""
    return context.notices_for(repo, agent)


@server.tool(annotations=READ_ONLY)
@said
def box(box: str, canvas: str | None = None, words_only: bool = False) -> BoxContext:
    """Everything about one plan box: its words, the commits that built it, the code regions stacked under it,
    its related boxes and why, the decisions its words and code carry, and its open notice if it is behind.
    box: its address, its name, or a number such as "13"; canvas: only when the name is on several canvases.
    words_only: just its words, the ids they cite and its related boxes - much smaller for a plan box."""
    return context.box_context(box, canvas, words_only)


@server.tool(annotations=READ_ONLY)
@said
def outline(canvas: str) -> OutlineAnswer:
    """One canvas as a table of contents: every box's name, address and hex ref, with when its words last
    changed and by whom - no words. Small however large the canvas is: read it first, pick the box by its
    place or its date ('current', 'latest'), then open only that box with box(..., words_only=True)."""
    return context.outline(canvas)


@server.tool(annotations=READ_ONLY)
@said
def find(query: str, k: int = 8, state: str | None = None) -> FindAnswer:
    """The boxes about a subject, by meaning, across every bound canvas - best first. k: how many, up to 25.
    Each box says how far it is built: built, partly built, planned, "in a plan, no checklist", or record (outside
    every build plan: how something works, a rule). A planned box is work not built yet: never answer from it as
    how things work now. A box not fully built lists what is still to do (left). Among close matches, what exists
    comes first. state: only boxes in that state."""
    return context.find_boxes(query, k, state)


@server.tool(annotations=READ_ONLY)
@said
def since(when: str | None = None, repo: str | None = None, map: int | None = None) -> SinceAnswer:
    """What changed since a moment (ISO time, e.g. 2026-11-10T09:00:00Z) or since a map was made (map: its run
    number, as a hex citation gives it): commits, writes to the plan, maps made, notices opened and closed -
    to catch up on work done by other agents."""
    return context.since(when, repo, map)


@server.tool(annotations=READ_ONLY)
@said
def shelf(canvas: str) -> ShelfAnswer:
    """Every box of one canvas - bound to a repository or not - each with its hex location (cite it by its
    ref, h:<canvas>/<totem id>/<box>), its words, the commits that built it, the code regions under it with
    their commits, the decisions they carry, and the maps the code is as of. One call per canvas."""
    return context.shelf(canvas)


@server.tool(annotations=READ_ONLY)
@said
def canvases() -> CanvasesAnswer:
    """The canvases the user added to AutomatU - the only ones it arranges, searches and serves - each with when
    it was added and the repositories bound to it."""
    return context.canvases_answer()


@server.tool(annotations=READ_ONLY)
@said
def agents() -> AgentsAnswer:
    """Which agents answer for which repository, since when, with their open notices."""
    return context.agents_answer()


@server.tool(annotations=READ_ONLY)
@said
def cards(query: str = "") -> CardsAnswer:
    """The parts of projects the user already built, as Build Planner cards: each named project > job > method >
    tools, with what it works on, takes and gives, the protocols it is joined through (MCP, A2A, ACP) and the plan
    boxes behind it (open them with box). Look here
    before designing a part again. query: a few words, all of which a card must hold, such as "structured data";
    none for every card."""
    return CardsAnswer(query=query, cards=planner.cards(query))


@server.tool(annotations=READ_ONLY)
@said
def design(name: str = "") -> DesignAnswer:
    """One design the user made in the Build Planner - its cards, where each came from, what each line between
    them means, which match or go through MCP, A2A or ACP, and the flows drawn through them, step by step - for checking whether the cards suit it. name: the design's name; none for the list of designs."""
    return planner.for_agent(name)


@server.tool(annotations=CITES)
@said
def cite(design: str, cites: list[CardCites], by: str) -> CiteAnswer:
    """Cites on a design's cards the plan boxes they stand for, shown to the user as box numbers at the top of each card.
    Only when the user asks. First design(name) for the cards and their ids, then outline(canvas) for a plan's boxes by name, or find(query)
    when a card's words do not name one; open a box with box(..., words_only=true) when its name leaves doubt. Cite the box that plans the
    part the card names, usually one, at most three; leave a card out when no box is about it - a missing citation is better than a wrong one.
    cites: the cards by id, each with its boxes' hex refs as those tools give them; send many cards in one call. by: your name, such as haiku.
    A call again replaces your own earlier citations on the cards it names and never the user's. The answer says what was refused and why, and
    which cards cite nothing yet."""
    return citing.cite(design, cites, by)


@server.tool(annotations=DRAWS)
@said
def draw(design: str, by: str, new: bool = False, regions: list[DrawRegion] = [], tunnels: list[DrawTunnel] = [], cards: list[DrawCard] = [], lines: list[DrawLine] = [],
         flows: list[DrawFlow] = [], remove_cards: list[str] = [], remove_lines: list[DrawLine] = [], remove_regions: list[str] = [],
         remove_tunnels: list[str] = [], remove_flows: list[str] = []) -> DrawAnswer:
    """Draws an architecture in the Build Planner, where the user watches it: adds, changes and removes cards, the lines between them, and
    the regions, tunnels and flows of a large design, all in one call when you like. Only when the user asks for a drawing, and only in a design made for agents; the user's own designs are refused.
    design: its name; with new=true a design of that name is made first. by: your own name, such as Claude or Antigravity, shown on each card
    you draw. cards: a new one needs a name and a job; to change one, give its id and only what changes. lines: from the card that gives to the
    card that takes, each by id or name, a card of the same call too; means says what passes along it, in the same words for lines that mean the
    same. remove_cards takes ids or names, and a card's lines go with it. Give no positions: AutomatU places everything, left to right along the lines.
    A large design: regions are named areas, each empty or inside another, and a card says its region by name. For a system too large for one
    picture give outer regions a place: each place is drawn far from the others, and a tunnel joins two of them; a line between cards of two places
    then goes through it by itself. A flow is one path of data: its steps are lines of the design in order, each starting at a card the flow
    has reached; the flows of one group are the layers of the 3D view, so give a group three to eight. Regions, tunnels and flows go by name:
    the same name again changes yours, and another agent's is refused.
    Draw only what you found in the code or the plan. Another agent's card you can change, so agree on it first; what the user put or changed is refused.
    The answer gives the new cards' ids, what was refused and why, the cards no line joins yet, those in no region, the lines that do not match,
    and the steps that start where their flow has not been.
    design(name) shows the whole of it."""
    return drawing.draw(design, by, new, cards, lines, remove_cards, remove_lines, regions, tunnels, flows, remove_regions, remove_tunnels, remove_flows)


def _wake_database() -> None:
    """Starts AutomatU's own database as the session opens, beside serving, so
    the desks that keep theirs in it find it up too (t-24f6dcef86). What goes
    wrong here is said by the first question that needs it."""
    try:
        localdb.wake(settings.get("database"))
    except Exception:
        pass


def run() -> None:
    threading.Thread(target=_wake_database, name="wake-database", daemon=True).start()
    server.run("stdio")
