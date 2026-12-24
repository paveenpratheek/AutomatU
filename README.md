# AutomatU
[![CI](https://github.com/paveenpratheek/AutomatU/actions/workflows/ci.yml/badge.svg)](https://github.com/paveenpratheek/AutomatU/actions/workflows/ci.yml)

**Keeps a project's plan and its code lined up.** AutomatU reads a repository's
code regions with the commits and recorded decisions behind them (through
GitX), reads the canvas that plans the project (through NoteX), and places each
piece of code under the plan box it does - or leaves it waiting when the plan
has not caught up. It shows the result as hexagon maps: what was planned, what
was built where, and what was built that the plan does not explain yet.

## Architecture

[![AutomatU, Knowledge Desk and Work Desks: what each part is and how they talk](docs/architecture.svg)](docs/architecture.svg)

AutomatU is box 2. It reads GitX and NoteX live, never copying the code or
the canvas, and keeps its own state (maps, placements, embeddings, desk chats)
in its own Postgres database. Knowledge Desk (box 3) and Work Desks (box 4)
live in a separate repository, Project WorkDesk: they reach AutomatU only
through its MCP server, its API and its A2A agents, never its database. Click
the diagram to open it full size.

## Where everything is explained

This README is only the front page. The plan, how every part works (algorithms,
architecture, tests, measurements, problems met and the commits that fixed
them) and the rules agents build it by all live on the **AutomatU canvas** in
File Fabric, read through NoteX:

- **AutomatU Build Plan** - the plan, box by box
- **AutomatU: how it works** - each built part explained, linked to its plan box
- **Rules and Criteria for Building Agents** - the workflow and the rules

The decisions behind the code are in this repository's GitX record, cited on
the canvas by id.

## Stack

Python 3.12 · PostgreSQL + pgvector (its own, or yours) · psycopg 3 · numpy ·
FastAPI + uvicorn · Ollama (bge-m3, local) · pytest · a small Node bridge to
GitX · the map view in plain browser JavaScript.

## Installing it

On Windows, in PowerShell:

```
irm https://raw.githubusercontent.com/paveenpratheek/AutomatU/main/install.ps1 | iex
```

The line needs no administrator, no Python and no Git: it uses
[uv](https://docs.astral.sh/uv/), and gets it when it is not there. Then, in any
folder of any terminal:

```
automatu                                   opens the terminal; /setup is on its line
```

AutomatU works with Git, Node.js 24 or newer, Ollama with `bge-m3`, GitX and
CanvasX Studio, which brings NoteX: setup finds them and installs what is
missing. No Docker: AutomatU runs its own Postgres, on this PC only, and starts
it when it is needed. `uv tool uninstall automatu` takes the program away and
leaves your data, in `.automatu` in your own folder.

## Using it

`automatu` alone opens the terminal: the name drawn large, where each letter is
one server, solid while it runs. Type `/` for the commands, move with the arrow
keys, or click a letter. The same commands work without it:

```
automatu setup                             what is missing, installed; the database too
automatu init sample                       a small finished project, to see a map in a minute
automatu init                              the workflow in the project you are in: rules for agents, a canvas with a plan
automatu bind <repo> <canvas> --totem "<plan totem>"      a canvas you have already
automatu align <repo>                      make a map
automatu status                            every server and its port
automatu start | stop | restart [server]   one, or all when none is named
automatu open studio                       its page in the browser
automatu logs automatu                     what it last said
automatu model [name]                      the search models, or choose RAGX's
automatu connect claude | antigravity      give the agent AutomatU, GitX and NoteX
automatu doctor                            check that every part works
```

The servers are `database`, `ollama`, `automatu`, `studio`, `notex`, `ragx` and
`canvasx`. They go on when the terminal closes. Stopping one that others need,
or that something else started, asks first. AutomatU is made for Windows. On
Linux the terminal is installed with `".[terminal]"`, and `setup` leaves Git,
Node.js and Ollama to you. It does not run on macOS yet.

Where things are on a PC is in one file, `.automatu\settings.json` in your own
folder. Every line in it can be left out:

```
{
  "home": "D:/AutomatU",                    where the database and the rest are kept
  "gitx": "D:/Project GitX",                GitX's folder
  "studio": "D:/CanvasX Studio",            CanvasX Studio's, which brings NoteX
  "database": "postgresql://...",           another Postgres with pgvector
  "ollama": "http://127.0.0.1:11434"
}
```

The environment goes before the file: `AUTOMATU_HOME`, `GITX_DIR`,
`AUTOMATU_STUDIO`, `NOTEX_RUNTIME`, `AUTOMATU_DB_URL` and `OLLAMA_URL`. With
another Postgres, such as the container in `docker-compose.yml`, leave out
`automatu db create`. On Linux, AutomatU's own Postgres is installed with
`".[dev,local]"`.

### Working on AutomatU itself

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest             Python tests
node --test "web/*.test.js"                map view tests
Copy-Item .venv\Scripts\automatu.exe ~\.local\bin      this copy is then the automatu of every folder
```

### Agents at the desks

The Agents button on a desk's hex places an agent at the desk: Antigravity
(`agy`) or Claude, on the model chosen, working in the project's folder. AutomatU
starts it with no app window over ACP and keeps it until it is detached or
AutomatU stops; its chat, its permission asks and its queue are on the hex, and
each desk's agent is an A2A agent at `http://127.0.0.1:7790/a2a/<desk>/` that
Work Desks' `ask_desk` reaches by the desk's name. It uses Work Desks' occupant,
guard and policy, so Work Desks is installed beside AutomatU:

```
.venv\Scripts\pip install -e "<Project WorkDesk folder>"
```

Then name Work Desks' tokens file in the settings, as `workdesks_tokens`. Each
agent keeps its folder in `desk-agents`, where AutomatU keeps everything else.

### A cloud showcase

On Cloud Run there is no NoteX, git repository or GitX, so the cloud AutomatU
(`AUTOMATU_MODE=cloud`, the `Dockerfile`) serves a showcase: the page for the
canvases you choose, worked out on your PC. The export makes each repository's
folder its name, hides other local paths, email addresses and phone numbers,
and refuses the Resume and rules canvases; the ingest checks it again.

```
.venv\Scripts\automatu export-showcase --canvas AutomatU --out showcase.json
automatu ingest-showcase showcase.json     with AUTOMATU_DB_URL set to the cloud database
```

It keeps every earlier map for the timeline's replay and the plan at each
version (`--newest-only` keeps just the newest maps). Read it at `/api/showcase`.

## License

Copyright (C) 2026 Paveen Pratheek.
AutomatU is free software under the **GNU Affero General Public License v3 or later**. See [LICENSE](LICENSE) and [NOTICE](NOTICE). The name "AutomatU" is not licensed for use by modified versions.
