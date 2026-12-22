"""The shapes of what AutomatU keeps and serves, as Pydantic models
(t-e7dd1752e3): a notice's commits, checked before a row is written; the
answers of /api/notices, /api/agents and /api/timeline, whose schema is
served at /api/openapi.json; and calibration.json, checked when it is loaded.

What AutomatU writes is checked strictly - an unknown or misspelled field is
refused, named. What it serves is typed as it goes out. The answer key's
shape is not here: it lives with the scorer, beside the key, outside the
repository, so AutomatU's code never knows the key (t-de773189d5).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SHA = r"^[0-9a-f]{7,40}$"
UTC = r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$"  # the store's clock: ISO, in UTC, ending in Z


class Strict(BaseModel):
    """Refuses a field it does not know, so a misspelling fails where it is made."""
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------- notices

class RegionRef(Strict):
    """A code region a commit changed, as it stood at the map the notice was made from."""
    id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    name: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)

    @model_validator(mode="after")
    def _lines_in_order(self) -> RegionRef:
        if self.end < self.start:
            raise ValueError(f"region {self.id} ends at line {self.end}, before it starts at {self.start}")
        return self


class NoticeCommit(Strict):
    """One commit a box is behind, or holds in progress (t-3f31f11ef2)."""
    sha: str = Field(pattern=SHA)
    at: str = Field(pattern=UTC)
    subject: str
    state: Literal["behind", "progress", "ticked"]
    ticked_by: str | None = Field(default=None, pattern=SHA)
    regions: list[RegionRef] = Field(min_length=1)


class Notice(BaseModel):
    id: int
    repo: str
    name: str
    box: str
    status: Literal["open", "closed"]
    opened_at: str
    updated_at: str
    commits: list[NoticeCommit]
    closed_at: str | None
    closed_by: str | None
    closed_how: Literal["done", "still-right", "ignored", "ticked"] | None
    closed_note: str
    behind: int = Field(ge=0)
    progress: int = Field(ge=0)


class NoticesAnswer(BaseModel):
    """/api/notices: the bell's count, the boxes behind, work in progress, the newest closed."""
    count: int = Field(ge=0)
    behind: list[Notice]
    progress: list[Notice]
    closed: list[Notice]


# ------------------------------------------------------------- agents

class AgentRepo(BaseModel):
    repo: str
    name: str
    since: str
    note: str
    behind: int = Field(ge=0)
    progress: int = Field(ge=0)


class Agent(BaseModel):
    agent: str
    repos: list[AgentRepo]


class AgentsAnswer(BaseModel):
    """/api/agents: who answers for which repository (t-268908a2b1)."""
    agents: list[Agent]


# ------------------------------------------------------------- the desks, as their cards

class DeskSkill(BaseModel):
    id: str
    name: str
    description: str = ""
    examples: list[str] = []


class DeskCard(BaseModel):
    """What a desk's A2A Agent Card says it is and does."""
    name: str
    description: str = ""
    version: str = ""
    skills: list[DeskSkill] = []


class DeskStep(BaseModel):
    step: str
    actor: str           # code, the agent or the user
    status: str
    started_at: str = ""


class DeskRun(BaseModel):
    task_id: str
    job: str
    state: str
    work: str | None = None
    started_at: str = ""
    step: DeskStep | None = None


class DeskAsk(BaseModel):
    """A permission ask or a question waiting on the user."""
    task_id: str
    kind: str
    text: str
    job: str | None = None
    asked_at: str = ""


class DeskLive(BaseModel):
    agent: str | None = None
    model: str | None = None
    runs: list[DeskRun] = []
    waiting: list[DeskAsk] = []


class DeskRecent(BaseModel):
    """A run lately, finished or not: for the bell and the history (box 21)."""
    task_id: str
    job: str
    state: str           # running, waiting, completed, failed, cancelled
    started_at: str = ""
    ended_at: str = ""
    said: str = ""


class DeskTracked(BaseModel):
    """A box a desk tracks, as Knowledge Desk serves it (K4): same, changed or
    gone since the desk's agent read it (t-e8412b6296)."""
    desk: str
    desk_name: str = ""
    hex: str
    address: str = ""
    canvas: str = ""
    state: str           # same, changed, gone
    read_at: str = ""


class Desk(BaseModel):
    url: str
    up: bool
    card: DeskCard | None = None
    live: DeskLive | None = None
    recent: list[DeskRecent] = []
    tracking: list[DeskTracked] = []
    note: str = ""


class KdSitter(BaseModel):
    sitting: int
    desk: str
    agent: str
    client: str = ""
    since: str | None = None
    last_seen: str | None = None
    away: bool = False


class KdDesk(BaseModel):
    """A desk the user created, as Knowledge Desk keeps it (box 25)."""
    slug: str
    version: int
    name: str
    role: str
    owner: str
    main_canvas: str
    attached: list[str] = []
    created_at: str | None = None
    changed_at: str | None = None
    sitting: list[KdSitter] = []


class KdCanvas(BaseModel):
    canvas: str
    boxes: int
    updated_at: str


class KdOverview(BaseModel):
    """What the Knowledge Desk tab shows: the desks, every tracked box, the index."""
    url: str
    up: bool
    note: str = ""
    slow: bool = False            # it is there but did not answer in time - not "not running"
    tracking_late: bool = False   # desks and index came, the tracked boxes did not in time
    desks: list[KdDesk] = []
    tracking: list[DeskTracked] = []
    canvases: list[KdCanvas] = []


class KdDeskChange(BaseModel):
    """Create, change or remove a desk, from AutomatU's own page."""
    desk: str | None = None
    name: str | None = None
    role: str | None = None
    main_canvas: str | None = None
    attached: list[str] | None = None
    owner: str | None = None


class KdDeskAnswer(BaseModel):
    done: bool
    desk: str | None = None
    version: int | None = None
    problem: str | None = None


# ------------------------------------------------------------ agents in AutomatU, one at each desk (box 30, t-e02af0ac56)

class DeskAgentStep(BaseModel):
    """One tool step of the work the agent is doing now."""
    title: str
    status: str              # working, done, failed


class DeskAgentMessage(BaseModel):
    """One line of a desk's chat: a message to the agent (from the user or
    another agent), its reply, a permission it asked for, or a note."""
    id: int
    at: str
    who: str                 # user, agent, or the caller that sent it: desk-agent-<slug>, main-agent, ...
    by: str                  # who, in words
    kind: str                # message, reply, ask, note
    text: str
    state: str = ""          # a message: queued, running, done, failed, stopped, taken back, not run; an ask: waiting, allowed, refused, not answered
    data: dict = {}


class DeskAgentModel(BaseModel):
    id: str
    name: str


class DeskAgentNow(BaseModel):
    """The agent placed at a desk, and what it is doing."""
    agent: str               # agy, claude
    model: str
    folder: str
    chosen_at: str
    state: str               # idle, starting, working, waiting
    working_on: int | None = None
    steps: list[DeskAgentStep] = []
    said: str = ""           # what it has said so far in the work it is on


class DeskAgentDesk(BaseModel):
    slug: str
    name: str
    role: str = ""
    main_canvas: str
    attached: list[str] = []
    owner: str = ""


class DeskAgentView(BaseModel):
    """What a canvas's Agents button opens: the desk whose Main canvas it is,
    the agent placed there - or the choice of one - and the chat."""
    canvas: str
    desk: DeskAgentDesk | None = None
    agent: DeskAgentNow | None = None
    messages: list[DeskAgentMessage] = []
    models: dict[str, list[DeskAgentModel]] = {}
    folder: str = ""         # where a newly chosen agent would work: the canvas's repository, if it plans one
    note: str = ""
    cloud_pass: dict | None = None  # cloud mode only: remaining Hex Agent questions and mode info (t-ae91ac2916)


class DeskAgentChoose(BaseModel):
    canvas: str
    agent: str
    model: str
    folder: str


class DeskAgentSend(BaseModel):
    canvas: str
    text: str


class DeskAgentAnswer(BaseModel):
    canvas: str
    ask: int
    allow: bool


# ------------------------------------------------------------- chat groups (box 41, 44)

class GroupMake(BaseModel):
    """The user makes a group and names the builders in it (with optional secret codes)."""
    name: str
    members: list[str]
    codes: dict[str, str] = {}


class GroupAdd(BaseModel):
    group: str
    members: list[str]
    codes: dict[str, str] = {}


class GroupCode(BaseModel):
    """Set or rotate one builder's secret code across all chat groups (t-ee0215aed4)."""
    name: str
    code: str
    group: str | None = None


class GroupRemove(BaseModel):
    """Remove a builder from a group while keeping its past messages (t-ee0215aed4)."""
    group: str
    name: str


class GroupPost(BaseModel):
    """The user's own message, as User: a new motive with its tag and names,
    or a reply in an open motive."""
    group: str
    text: str
    kind: str | None = None
    to: list[str] = []
    motive: str | None = None


class GroupClose(BaseModel):
    """Only the user closes a motive, saying what was concluded."""
    group: str
    motive: str
    conclusion: str


class DeskAgentItem(BaseModel):
    canvas: str
    item: int | None = None


class DeskRunStep(BaseModel):
    """One step of a run as the desk recorded it: who did it, how it ended,
    and what it cited, recorded, made or asked (box 21, t-2ddbfdabb6)."""
    step: str
    actor: str
    status: str          # running, done, problems, waiting, failed, interrupted
    started_at: str = ""
    ended_at: str = ""
    tries: int | None = None
    detail: dict = {}


class DeskRunAsk(BaseModel):
    kind: str            # question, permission, interrupt
    text: str
    asked_at: str = ""
    answered_at: str = ""
    answer: str = ""


class DeskRunDetail(BaseModel):
    """/api/desks/run: one run, step by step, with everything it asked."""
    desk: str
    task_id: str
    job: str
    state: str
    started_at: str = ""
    ended_at: str = ""
    said: str = ""
    steps: list[DeskRunStep] = []
    asks: list[DeskRunAsk] = []


class DesksAnswer(BaseModel):
    """/api/desks: each desk as its Agent Card, with what it is doing and what
    waits on the user (box 22, t-2b6d9b3541). Read only: AutomatU answers nothing."""
    desks: list[Desk]


class ArrangementSave(BaseModel):
    """The editor's Save: a job's steps for a desk (box 20, t-d966145acd)."""
    desk: str
    job: str
    steps: list[dict]
    note: str = ""


class GrantsSave(BaseModel):
    """The editor's grants for a desk: canvases its agent may write, desks it may ask (t-7d4389282b)."""
    desk: str
    writes: list[str] = []
    asks: list[str] = []


class SaveAnswer(BaseModel):
    saved: bool
    version: int | None = None
    problems: list[str] = []


class InterruptAsk(BaseModel):
    """The user's interrupt from the Agents tab: which desk, which task (box 23)."""
    desk: str
    task: str


class InterruptAnswer(BaseModel):
    """What the desk said to the user's interrupt: whether it stopped, and why not."""
    interrupted: bool
    why: str = ""


# ------------------------------------------------------------- the timeline

class Phase(BaseModel):
    canvas: str
    totem: str | None
    plan: str | None = None     # the plan whose labelled totems join the plan totem (t-6270f1ab54)
    start: str
    end: str | None
    rebuilt: bool
    note: str
    versions: list[str]
    commits: int
    thoughts: int
    settled: int
    maps: int


class TimelineCommit(BaseModel):
    sha: str
    at: str
    subject: str


class TimelineThought(BaseModel):
    id: str
    at: str
    kind: str | None
    outcome: str | None
    settled: str
    text: str


class TimelineMap(BaseModel):
    id: int
    at: str
    head: str
    placed: int
    regions: int


class Drift(BaseModel):
    """A box's open notice, as the Code map's panels show it."""
    id: int
    box: str
    behind: int
    progress: int
    commits: list[NoticeCommit]


class Timeline(BaseModel):
    """/api/timeline: a bound repository in time (t-25f10ce5fd)."""
    repo: str
    canvas: str
    now: str
    phases: list[Phase]
    commits: list[TimelineCommit]
    thoughts: list[TimelineThought]
    maps: list[TimelineMap]
    drift: list[Drift]


# ------------------------------------------------------------- what an agent can ask (the MCP server, t-5fece0836c)

class StackCommit(BaseModel):
    sha: str
    subject: str


class StackRegion(BaseModel):
    """A code region placed under a box on the newest map."""
    id: str
    file: str
    name: str
    start: int
    end: int
    commits: list[StackCommit]


class RelatedBox(BaseModel):
    box: str
    by: str  # code, link or meaning
    why: list[str]


class Decision(BaseModel):
    """A thought the box's words or its code carry, as GitX holds it - and the
    later thought that superseded it, if one did, so no reader takes it for how
    things are now (t-5df729e232)."""
    id: str
    kind: str | None
    outcome: str | None
    settled_in: str
    text: str
    superseded_by: str | None = None


class Hex(BaseModel):
    """A box's lasting place: its canvas, its totem by the totem's lasting id,
    and the box (t-112509dee9). `ref` is how an agent cites it."""
    ref: str            # h:<canvas>/<totem id, or its name when it has none>/<box>
    canvas: str
    totem_id: str | None
    totem: str | None
    box: str
    address: str


class MapRef(BaseModel):
    """The map a bound repository's code is as of."""
    repo: str
    run: int
    made_at: str
    head: str


class BoxFile(BaseModel):
    """A file on a box: its name, and its ref - <canvas id>/<file id> - to look at it
    with NoteX's notex_file, or to hand it over cited as [file:<ref>] (t-434a6ce14f)."""
    name: str
    ref: str


class BoxContext(BaseModel):
    """Everything AutomatU knows about one box, read where it lives."""
    canvas: str
    address: str
    name: str
    words: str
    built_by: list[str]  # the commits named on its [x] lines
    plans: list[str]  # the repositories whose plan this box is in
    stack: list[StackRegion]
    stack_more: int  # regions under it beyond those listed
    related: list[RelatedBox]
    decisions: list[Decision]
    behind: Drift | None
    note: str
    hex: Hex | None = None
    maps: list[MapRef] = []
    cites: list[str] = []  # the thought ids and commits its words name, which the words are read without (t-17598edada)
    files: list[BoxFile] = []  # the files on it, each with the ref to cite it by (t-9be31d1f93)


class OutlineBox(BaseModel):
    """One box of a canvas by its place and its date, without its words (t-ad3042d1cc)."""
    name: str
    address: str
    hex: str            # the box's hex ref, to open it with box or cite it
    changed_at: str | None  # when its words last changed; with exact false, only that they have not changed since then
    changed_by: str | None
    exact: bool = True  # false: unchanged since the canvas's history began, or no history is kept


class OutlineAnswer(BaseModel):
    """A canvas's boxes as a table of contents: open the one you need with box."""
    canvas: str
    history: bool       # whether NoteX keeps this canvas's history, which the dates come from
    totems: list[str]
    boxes: list[OutlineBox]
    note: str


class FoundBox(BaseModel):
    canvas: str
    address: str
    name: str
    score: float                # how close in meaning, as embedded; the order also leans to built work
    words: str                  # begins with the state, e.g. "[planned: 0 of 5 done]", so a skim sees it first
    hex: Hex | None = None
    # How far the box is built, from its checklist and its totem (t-781b128e5f):
    # built, partly built, planned, "in a plan, no checklist", or record - a box
    # outside every build plan, such as how something works.
    state: str = "record"
    done: int = 0               # its "[x]" lines
    total: int = 0              # all its checklist lines
    built_by: list[str] = []    # the commits named on its "[x]" lines
    # What is still to do: its "[ ]" lines, whole, however far into the box they
    # sit - words stops at 400 characters, which left an agent taking over a
    # partly built box with "6 of 8 done" and not which 2 (t-48f903aaad).
    left: list[str] = []


class ShelfBox(BaseModel):
    """One box on the shelf, with all that stands with it."""
    hex: Hex
    name: str
    words: str
    built_by: list[str]
    plans: list[str]
    regions: list[StackRegion]
    regions_more: int
    decisions: list[Decision]
    # The repositories whose plan totem holds this box, built or not: with no
    # ticked commit and no code under it, a box in a plan is still a plan
    # (t-0881cc76fe).
    in_plan: list[str] = []


class ShelfAnswer(BaseModel):
    """Every box of one canvas with its hex location (t-07b5e52886)."""
    canvas: str
    maps: list[MapRef]
    boxes: list[ShelfBox]
    note: str


class AddedCanvas(BaseModel):
    """One canvas the user added to AutomatU (box 24)."""
    canvas: str
    added_at: str
    repos: list[str]


class CanvasesAnswer(BaseModel):
    """The canvases in AutomatU - the only ones it answers about."""
    canvases: list[AddedCanvas]
    note: str


class CanvasAsk(BaseModel):
    """Add or remove one canvas, from AutomatU's own page."""
    canvas: str


class CanvasChange(BaseModel):
    canvas: str
    changed: bool
    problem: str | None = None


class NearRepo(BaseModel):
    """A git repository a canvas's hex can link (box 31): its folder, whether it
    has a GitX record, and the canvas and plan totem it is bound to now, if any."""
    repo: str
    name: str
    gitx: bool
    canvas: str | None = None
    totem: str | None = None
    plan: str | None = None


class NearRepos(BaseModel):
    repos: list[NearRepo]


class BindAsk(BaseModel):
    """Link a repository to the canvas that plans it, from AutomatU's own page:
    the same bind as automatu bind, replace saying the user confirmed a move."""
    repo: str
    canvas: str
    totem: str | None = None
    plan: str | None = None     # every totem labelled <Totem plan="..."> with it joins the plan (t-6270f1ab54)
    replace: bool = False


class BindChange(BaseModel):
    repo: str
    canvas: str
    totem: str | None = None
    plan: str | None = None
    changed: bool
    was: str | None = None      # where it was bound before, when it moved
    problem: str | None = None


class FindAnswer(BaseModel):
    query: str
    boxes: list[FoundBox]


class SinceWrite(BaseModel):
    at: str
    by: str
    totems: list[str]


class SinceRepo(BaseModel):
    repo: str
    canvas: str
    commits: list[TimelineCommit]
    plan_writes: list[SinceWrite]
    maps: int


class SinceAnswer(BaseModel):
    """What changed since a moment, so an agent on another platform can catch up."""
    since: str
    repos: list[SinceRepo]
    notices_opened: list[Notice]
    notices_closed: list[Notice]


# ------------------------------------------------------------- calibration.json

class CalibrationResult(Strict):
    known: int = Field(ge=0)
    placed: int = Field(ge=0)
    shared: int = Field(ge=0)
    placements: int = Field(ge=0)
    correct: int = Field(ge=0)
    wrong: int = Field(ge=0)
    precision: float = Field(ge=0, le=1)
    coverage: float = Field(ge=0, le=1)
    top1: float = Field(ge=0, le=1)


class SelfTest(Strict):
    """The pass mark for AutomatU's own code, fixed before it runs (t-318ebf8e44)."""
    minPrecision: float = Field(ge=0, le=1)
    minCoverage: float = Field(ge=0, le=1)
    truth: str


class CalibrationVote(Strict):
    """How close calls are settled by the neighbours' vote (t-4c304baf12): tuned on
    one repository's boxes and checked on another's it never saw (t-8ba9961859)."""
    top: int = Field(ge=1)
    minVotes: int = Field(ge=1)
    share: float = Field(gt=0, le=1)
    tunedOn: str
    checkedOn: str
    checkedBefore: CalibrationResult   # the checking repository without the vote
    checkedAfter: CalibrationResult    # and with it


class Calibration(Strict):
    """calibration.json: the placement numbers and how they were found."""
    made: str
    model: str
    canvas: str
    repos: dict[str, str]
    wrongCost: float = Field(gt=0)
    minScore: float = Field(ge=-1, le=1)
    minMargin: float = Field(ge=0)
    overlap: float = Field(default=0, ge=0)
    maxShared: int = Field(default=3, ge=1)
    result: CalibrationResult
    selfTest: SelfTest
    vote: CalibrationVote | None = None


# ------------------------------------------------------------- the Build Planner (box 45)

class Protocol(BaseModel):
    """One protocol a card is joined through (t-9d737027b0)."""
    id: str = ""
    kind: Literal["MCP", "A2A", "ACP"]   # ACP is the Agent Client Protocol (t-575b36d351)
    role: Literal["", "client", "host", "server", "agent"] = ""   # an MCP is a client, host or server (t-1fe58d8ce1), an ACP a client or agent (t-6210cbf1fa); empty when nobody chose
    name: str = ""             # the server's or the agent's own name, when it came from a repository
    tools: list[str] = []      # an MCP's tools, an A2A agent's skills, the agents an ACP client starts, or the program an ACP agent runs as
    type: Literal["", "stdio", "sse", "http"] = ""   # of an MCP or ACP; http is Streamable HTTP
    bearer: bool = False       # whether it is authorized with a bearer token
    token: str = ""            # where that token is kept, never the token (t-15abc68b56)


class LibraryCard(BaseModel):
    """One part of a project already built, named by its path (t-861054f778)."""
    id: int | None = None
    project: str
    job: str
    method: str
    tools: str = ""
    works_on: str = ""
    takes: list[str] = []
    gives: list[str] = []
    finds: list[str] = []      # what someone looking for it would say
    boxes: list[str] = []      # the hex refs of the plan boxes behind it
    protocols: list[Protocol] = []


class PlacedCard(BaseModel):
    """A card in a design: the design's own copy (t-9b763d34c1), or, with no
    card, one the user wrote."""
    id: str
    card: int | None = None
    project: str = ""
    job: str
    method: str
    tools: str = ""
    works_on: str = ""
    takes: list[str] = []
    gives: list[str] = []
    boxes: list[str] = []      # the plan boxes it cites, by hex ref
    cited: dict[str, str] = {}  # each box an agent cited, to the agent's name; the rest are the user's or the library's
    protocols: list[Protocol] = []
    was: str = ""              # the path of the card it was made from, as it was then
    shape: Literal["", "store", "files", "person"] = ""   # what it is, by how it is drawn; none for a step (t-1f21fed948)
    x: float = 0
    y: float = 0
    by: str = ""               # the agent that drew it (t-0aefeadbab); empty when the user put it there
    edited: str = ""           # who changed its words since: another agent, or "user", and then it is the user's (t-7a82dc4984)
    held: bool = False         # in an agents' design, the user put it where it is, so it stays there (t-433bbecb98)


class PlanLine(BaseModel):
    a: str                     # the card that gives
    b: str = ""                # the card that takes; empty while a line through a tunnel is loose at its other side
    p: str = ""                # the protocol of a it leaves by, when it leaves by one
    q: str = ""                # the protocol of b it ends at, when it ends at one (t-70852f365b)
    k: str = ""                # its kind, by id: what the line means; none for a plain line
    f: dict[str, int] = {}     # its step in each flow it is in, by the flow's id (t-9e689d8498)
    t: str = ""                # the tunnel it goes through, by id (t-ade0c40d04)
    e: Literal[0, 1] = 0       # the end it goes in by
    n: int = Field(0, ge=0, le=100_000)   # while loose, what tells it from others out of the same card
    by: str = ""               # the agent that drew it; empty for one of the user's


class PlanPoint(BaseModel):
    x: float = Field(ge=-1e6, le=1e6)
    y: float = Field(ge=-1e6, le=1e6)


class PlanTunnel(BaseModel):
    """Two ends, however far apart: a line into one comes out of the other (t-deb71e8186)."""
    id: str
    name: str
    ends: list[PlanPoint] = Field(min_length=2, max_length=2)
    at: list[str] = []         # one an agent drew: the two places it joins (t-11fdaa9c8f)
    by: str = ""               # the agent that drew it; empty for one of the user's. As are the three below, in the same words
    edited: str = ""           # "user" when the user changed it since, and then it is the user's (t-604248bd66)
    held: bool = False         # the user moved it, so it stays there


class PlanFlow(BaseModel):
    """A flow of a design: a layer of some of its lines, in order (t-acf6c49c3e)."""
    id: str
    name: str
    g: str = ""   # the group it is kept in, by id; none when empty (t-97e9ccf5c9)
    by: str = ""
    edited: str = ""


class PlanGroup(BaseModel):
    """A group a design's flows are kept in, such as one system drawn through a tunnel (t-97e9ccf5c9)."""
    id: str
    name: str
    by: str = ""
    edited: str = ""


class LineKind(BaseModel):
    """A kind of line in a design: how it is drawn, and by its name what it means (t-b21c8e1989)."""
    id: str
    name: str
    color: Literal["rust", "green", "violet", "blue", "amber", "pink", "black", "grey"] = "grey"
    dash: Literal["solid", "dash", "dot", "dashdot"] = "solid"
    by: str = ""               # the agent whose line it was made for; empty for one of the user's


class PlanRegion(BaseModel):
    """A named area behind a design's cards (t-f38685b4c8)."""
    id: str
    name: str
    x: float = Field(ge=-1e6, le=1e6)
    y: float = Field(ge=-1e6, le=1e6)
    w: float = Field(gt=0, le=1e6)
    h: float = Field(gt=0, le=1e6)
    place: str = ""            # one an agent drew, in no other: the part of the drawing it is in, far from the others; empty for the main one (t-11fdaa9c8f)
    by: str = ""
    edited: str = ""
    held: bool = False


class DesignMake(BaseModel):
    name: str


class DesignSave(BaseModel):
    id: int
    rev: int
    name: str
    cards: list[PlacedCard] = []
    lines: list[PlanLine] = []
    regions: list[PlanRegion] | None = None   # None: the page knows of none, so they stay as they are (t-5ba6e035fb)
    kinds: list[LineKind] | None = None       # None: a page from before lines had kinds; they and the lines' own stay
    flows: list[PlanFlow] | None = None       # None: as kinds
    groups: list[PlanGroup] | None = None     # None: as kinds
    tunnels: list[PlanTunnel] | None = None   # None: as kinds
    back: list[str] = []       # the cards undo brought back, by id: each has the plan boxes it cited (t-35a46c4980)


class DesignCopy(BaseModel):
    id: int
    name: str


class DesignRemove(BaseModel):
    id: int


class CardsAnswer(BaseModel):
    query: str = ""
    cards: list[LibraryCard] = []


class DesignCard(BaseModel):
    id: str                    # to name it to cite
    path: str
    kind: str = "step"         # what the user drew it as: step, data store, files, person or agent
    region: str = ""           # the region it lies in, the outer one first
    came_from: str
    changed: bool = False
    works_on: str = ""
    takes: list[str] = []
    gives: list[str] = []
    boxes: list[str] = []      # the plan boxes it cites
    cited: dict[str, str] = {}  # which of them an agent cited, and which agent
    protocols: list[str] = []  # each in words: its type, its token's place, its tools
    joined: bool = False
    drawn_by: str = ""         # the agent that drew it, in a design made for agents
    changed_by: str = ""       # who changed it since: an agent, or "user"


class DesignLine(BaseModel):
    source: str
    target: str
    means: str = ""            # what the user says passes along it, the name of its kind
    tunnel: str = ""           # the tunnel it goes through, when the cards are drawn in places apart
    through: str = ""          # the protocol it leaves by, such as "MCP client"
    into: str = ""             # the protocol it ends at, such as "MCP host"
    matches: bool | None = None
    why: str = ""


class DesignFlow(BaseModel):
    """One path the user drew through a design, its lines in order."""
    name: str
    group: str = ""
    steps: list[str] = []


class DesignAnswer(BaseModel):
    """A design as an agent reads it, with the names of every design."""
    designs: list[str] = []
    name: str = ""
    agents: bool = False       # made for agents to draw in; any other is the user's own, only read
    saved_at: str = ""
    regions: list[str] = []
    kinds: list[str] = []      # the kinds of line in its legend, with how each is drawn
    cards: list[DesignCard] = []
    lines: list[DesignLine] = []
    flows: list[DesignFlow] = []
    tunnels: list[str] = []    # each with how many lines go through it, and how many of them are loose
    how_to_use: str = ""


class DrawCard(Strict):
    """A card an agent draws, or changes by its id. AutomatU decides where it goes."""
    id: str = ""               # an existing card's, such as a7, to change it; left out for a new one
    name: str | None = None    # what the part is, shown large on the card; left out, it stays as it is, as all below
    job: str | None = None     # what it does for the system, in a word or two; a new card needs it and a name
    tools: str | None = None   # what it is made with, such as "Python" or "BM25 + vectors"
    works_on: str | None = None   # the data it works on
    takes: list[str] | None = None   # what comes into it, each in a word or two
    gives: list[str] | None = None   # what it gives; a line to a card that takes none of it is marked
    kind: Literal["step", "data store", "files", "person or agent"] | None = None   # what it is, by its shape
    region: str | None = None  # the region it lies in, by name; empty for none


class DrawLine(Strict):
    """A line from the card that gives to the card that takes. Between two places it goes through the tunnel that joins them."""
    source: str                # each a card's id or its name, one drawn in the same call too
    target: str
    means: str = ""            # what passes along it, in a few words; lines meaning the same are drawn alike
    through: str = ""          # the tunnel, only where more than one joins the two places


class DrawRegion(Strict):
    """A named area holding the cards that belong together. Its size and spot are AutomatU's to work out."""
    name: str                  # one that is there already is changed
    inside: str | None = None  # the region it lies inside, by name; empty for none
    place: str | None = None   # the part of the drawing an outer region is in, by a name of your own: places are drawn far apart and joined by tunnels; empty for the main one


class DrawTunnel(Strict):
    """A way between two places drawn far apart."""
    name: str
    places: list[str] = Field(min_length=2, max_length=2)   # the names regions gave their places; empty for the main one


class DrawStep(Strict):
    """One step of a flow: a line of the design, by its two cards' ids or names."""
    source: str
    target: str


class DrawFlow(Strict):
    """One path of data through the design. The flows of a group are the layers of the 3D view."""
    name: str                  # one that is there already is changed
    group: str | None = None   # made when there is none of that name
    steps: list[DrawStep] | None = None   # all of its steps, in order; each starts at a card the flow has reached


class DrawnCard(BaseModel):
    id: str
    name: str


class RefusedDraw(BaseModel):
    what: str
    why: str


class DrawAnswer(BaseModel):
    """What one drawing did, and what to look at in the design as it is now."""
    design: str
    made: bool = False
    drawn: list[DrawnCard] = []      # the cards added or changed, with their ids
    removed: list[str] = []
    refused: list[RefusedDraw] = []
    cards: int = 0                   # how many the design holds now
    lines: int = 0
    regions: int = 0
    tunnels: int = 0
    flows: int = 0
    not_joined: list[str] = []       # the cards no line joins yet
    not_matching: list[str] = []     # the lines whose card gives nothing the next one takes
    in_no_region: list[str] = []     # the cards in no region, in a design that has some
    flow_gaps: list[str] = []        # the steps that start at a card their flow has not reached


class CitableBox(BaseModel):
    """A box a card can cite."""
    ref: str                   # h:<canvas>/<totem id>/<box>
    canvas: str
    totem: str
    name: str
    plan: bool = False         # it is in a build plan


class CiteChange(BaseModel):
    """The user's own citing or taking back of one box."""
    id: int
    card: str
    add: str = ""
    remove: str = ""


class CardCites(BaseModel):
    """The plan boxes one card stands for, as an agent found them."""
    card: str                  # the card's id in the design, such as c7
    boxes: list[str] = []      # hex refs, as outline, find and box give them


class CitedCard(BaseModel):
    card: str
    name: str
    boxes: list[str] = []      # all it cites now, the user's own too


class RefusedCite(BaseModel):
    card: str
    box: str = ""
    why: str


class CiteAnswer(BaseModel):
    design: str
    cards: list[CitedCard] = []
    refused: list[RefusedCite] = []
    uncited: list[str] = []    # the cards that cite nothing yet


class RepoParam(BaseModel):
    """One thing a tool takes."""
    name: str
    type: str = ""
    needed: bool = False


class RepoTool(BaseModel):
    """An MCP tool, an A2A skill, or an agent started over ACP, as a repository's code declares it (t-44d9a62fb5)."""
    name: str
    does: str = ""
    takes: list[RepoParam] = []
    gives: str = ""            # what its code says it returns; empty when it does not say
    file: str = ""             # empty when only the running server told of it
    line: int = 0
    maybe: bool = False        # added only under a condition, so it may not be offered
    offered: bool | None = None   # whether the running server offers it; None until it is checked


class RepoServer(BaseModel):
    """An MCP server, an A2A agent, or an ACP client or agent found in a repository."""
    kind: Literal["MCP", "A2A", "ACP"]
    role: Literal["", "client", "agent"] = ""   # of an ACP (t-d7f1873651)
    calls: list[str] = []      # what an ACP client asks of its agent
    answers: list[str] = []    # what an ACP client or agent answers the other side
    name: str
    file: str
    types: list[str] = []      # stdio, http (Streamable HTTP) or sse
    bearer: bool = False
    tools: list[RepoTool] = []
    unread: list[str] = []     # where a tool is added in a way that could not be read
    works: bool | None = None  # None until it is checked
    said: str = ""


class RepoServers(BaseModel):
    servers: list[RepoServer] = []


class RepoCheck(BaseModel):
    repo: str
    file: str
