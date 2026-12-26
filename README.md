# AutomatU
[![CI](https://github.com/paveenpratheek/AutomatU/actions/workflows/ci.yml/badge.svg)](https://github.com/paveenpratheek/AutomatU/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/paveenpratheek/AutomatU)](https://github.com/paveenpratheek/AutomatU/releases/latest)

**Keeps a project's plan and its code lined up.** AutomatU reads a repository's
code regions with the commits and recorded decisions behind them (through
GitX), reads the canvas that plans the project (through NoteX), and places each
piece of code under the plan box it does - or leaves it waiting when the plan
has not caught up. It shows the result as hexagon maps: what was planned, what
was built where, and what was built that the plan does not explain yet.

## Installing it

On Windows, in PowerShell:

```
irm https://raw.githubusercontent.com/paveenpratheek/AutomatU/main/install.ps1 | iex
```

The line needs no administrator, no Python and no Git: it uses
[uv](https://docs.astral.sh/uv/), and gets it when it is not there. From then on
`automatu`, typed in any folder of any terminal, opens AutomatU's own terminal.
The first time, type there:

1. `/setup` - finds what AutomatU works with and downloads what is missing, after
   asking once. Windows may ask you to allow some of it. When the downloads are done
   it asks which folder they go in.
2. `/open canvasx` - starts CanvasX Studio and shows its own setup, where you choose
   the folder your canvases are kept in. From then on it shows CanvasX.
3. `/start all` - starts the other servers.
4. `/init sample` - makes a small finished project; `/open automatu` shows its map.
5. `/agents claude` or `/agents antigravity` - gives your agent AutomatU, GitX and
   NoteX.
6. `/doctor` - checks that every part works. If something does not and its advice
   does not help, `/doctor report` sends it to AutomatU's maker.

| What setup installs | Why |
|---|---|
| Git, and Node.js 24 or newer | GitX and CanvasX Studio run on them |
| Ollama, with `bge-m3` and `embeddinggemma-2` | the search models, on your PC |
| [GitX](https://github.com/paveenpratheek/Project-GitX) | the commits and the decisions behind them |
| [CanvasX Studio](https://github.com/paveenpratheek/CanvasX-Studio) | the canvases: it brings NoteX, RAGX and CanvasX |
| a Postgres of AutomatU's own | where the maps are kept, on this PC only; no Docker |

That is about 4 GB to download on a PC that has none of it.

**If you have GitX or CanvasX Studio already,** `/setup` shows the folder it found them
in and asks whether to use them. They are then left as they are, and your canvases stay
where they were. If it does not find yours, press `h` and choose its folder.

**Where it goes:** GitX, CanvasX Studio and AutomatU's own files - its database, its
backups and later versions - go into the one folder you choose, on any drive of the PC
that is formatted as NTFS. Git, Node.js and Ollama go where their own installers put
them, on the drive Windows is on, and Ollama keeps its models in `.ollama` in your own
folder. AutomatU's settings stay in `.automatu` there, so it can find the rest.
`/status` shows every folder, and the one your canvases are in.

AutomatU is made for Windows. It does not run on macOS yet. Knowledge Desk, chat
groups and agents at desks need Work Desks, which is not public yet, so they are
not in this version.

### When something does not work

`/doctor` says beside each part what to do. If that does not help, type
`/doctor report`, and after it what you were doing. AutomatU writes what the doctor
found and the newest lines of its logs into a file, and takes out the names of
people, projects, canvases and folders, and passwords and keys, as far as it can
tell them. You can read the file first, and take out more. Only after your yes does
anything leave your PC: the report is locked, so that only AutomatU's maker and the
people who help fix it can read it, and GitHub opens in your browser with it filled
in. You send it there with your own account, and the answer comes to that page.
Everybody can see that page, but on it only the version, your system and which parts
need a look. Without a GitHub account, hand the file to whoever helps you.

### A newer version, a fixed one, and taking it away

- **The newest:** `/update` in the terminal, or `automatu update` without it. It
  shows what is new and asks once. It saves your data to a file, tries the new
  version on a copy, and only then changes over: the servers stop for that and start
  again, and the terminal opens as the new version. If something does not work, the
  version you had comes back by itself, with your data as it was.
- **The one before:** `/update back`, or `automatu update back`.
- **From release 0.1.0,** which has no `/update` yet: type `automatu stop all`, and
  run the install line again. Your data stays.
- **One [release](https://github.com/paveenpratheek/AutomatU/releases), such as 0.1.0:** type
  `automatu stop all`, and:

  ```
  $env:AUTOMATU_FROM = 'https://github.com/paveenpratheek/AutomatU/archive/refs/tags/v0.1.0.zip'
  irm https://raw.githubusercontent.com/paveenpratheek/AutomatU/v0.1.0/install.ps1 | iex
  ```

- **Taking it away:** `uv tool uninstall automatu`. It leaves the folder you chose,
  with your data in it, `.automatu` in your own folder, and the programs setup
  installed.

The install line brings the newest release. `/update` looks for a new version only
when you type it, moves the GitX and the CanvasX Studio that setup fetched to the ones
the new version was tried with, and never touches your projects, your canvases, or a
GitX or CanvasX Studio in a folder of your own. The last three backups are in
`backups` in AutomatU's folder; `automatu db backup` makes one whenever you want, and
`automatu db restore FILE` puts one back.

## Using it

`automatu` alone opens the terminal: the name drawn large, where each letter is
one server, solid while it runs: `automatu`, `ollama`, `gitx`, `studio`, `notex`,
`ragx`, `canvasx`, and you, the U. Type `/` for the commands, move with the arrow
keys, or click a letter. While something works, a light runs above the line you type
in, with what it is and for how long. What you type meanwhile waits its turn, and Esc
takes the last one back. The same commands work without the terminal:

```
automatu setup [--folder D:\AutomatU]      what is missing, installed; the database too
automatu init sample                       a small finished project, to see a map in a minute
automatu init                              the workflow in the project you are in: rules for agents, a canvas with a plan
automatu bind <repo> <canvas> --totem "<plan totem>"      a canvas you have already
automatu align <repo>                      make a map
automatu status                            every server and its port, and the folders
automatu start | stop | restart [server]   one, or all when none is named
automatu open canvasx                      its page in the browser
automatu logs automatu                     what it last said
automatu model [name]                      the search models, or choose RAGX's
automatu connect claude | antigravity      give the agent AutomatU, GitX and NoteX
automatu doctor                            check that every part works
automatu doctor report <what you did>      the same, and send what is wrong to AutomatU's maker
automatu update [back]                     the newest version, or the one before
automatu canvas                            the canvases in AutomatU, and the projects each one plans
automatu desk                              the desks you made, who sits there, and their flows
automatu agentchat [group]                 the agents' chats in this window, for reading
automatu theme light | dark                the terminal's colours; dark until you choose
```

In the terminal, `canvas`, `desk` and `agentchat` are `/automatu -canvas`,
`/automatu -desk` and `/automatu -agentchat`, which opens the chats in a second
window; `/automatu -help` lists them. The last two need Work Desks.

The servers are those seven and `database`, which has no letter: it starts with
`automatu` and is seen in `automatu status`. They go on when the terminal closes.
Stopping one that others need, or that something else started, asks first. `gitx`
ties each decision to the commit that carries it out; agents read and record
decisions without it.

On Linux, where only the tests are run, the terminal is installed with
`".[terminal]"`, and `setup` leaves Git, Node.js and Ollama to you.

Where things are on a PC is in one file, `.automatu\settings.json` in your own
folder. Every line in it can be left out:

```
{
  "home": "D:/AutomatU",                    the folder chosen in setup: the database and the rest
  "gitx": "D:/Project GitX",                GitX's folder
  "studio": "D:/CanvasX Studio",            CanvasX Studio's, which brings NoteX
  "database": "postgresql://...",           another Postgres with pgvector
  "theme": "light",                         the terminal's colours, as /theme leaves them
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
guard and policy, so Work Desks, which is not public yet, is installed beside
AutomatU:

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

## Architecture

[![AutomatU, Knowledge Desk and Work Desks: what each part is and how they talk](docs/architecture.svg)](docs/architecture.svg)

AutomatU is box 2. It reads GitX and NoteX live, never copying the code or
the canvas, and keeps its own state (maps, placements, embeddings, desk chats)
in its own Postgres database. Knowledge Desk (box 3) and Work Desks (box 4)
live in a separate repository, Project WorkDesk, which is not public yet: they
reach AutomatU only through its MCP server, its API and its A2A agents, never
its database. Click the diagram to open it full size.

## Where everything is explained

AutomatU is built with its own workflow. The plan, how every part works
(algorithms, architecture, tests, measurements, problems met) and the rules
agents build it by live on the **AutomatU canvas** in File Fabric, and the
decisions behind the code in its GitX record. Both are kept on the author's PC
and are not in this repository.

What is here is each commit's message: why the change was made, what was turned
down and how it was checked, with the decisions it rests on named by their ids
(`t-...`). The code names the same ids where a decision explains it.

## Stack

Python 3.12 · PostgreSQL + pgvector (its own, or yours) · psycopg 3 · numpy ·
FastAPI + uvicorn · Textual (the terminal) · Ollama (bge-m3, local) · pytest · a small Node bridge to
GitX · the map view in plain browser JavaScript.

## License

Copyright (C) 2026 Paveen Pratheek.
AutomatU is free software under the **GNU Affero General Public License v3 or later**. See [LICENSE](LICENSE) and [NOTICE](NOTICE). The name "AutomatU" is not licensed for use by modified versions.
