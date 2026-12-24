"""Making a map: read a bound repository and its canvas, place its regions, and
keep the result as a snapshot (map_run + placement) - so a map made today reads
the same tomorrow even if the code or the canvas has moved (t-42b6c9355c).
"""
from __future__ import annotations

import json
import subprocess
import os
from pathlib import Path

from pydantic import ValidationError

from . import settings
from .align import Numbers, Vote, neighbours_of, place_regions
from .binding import binding_of, plan_sections, remember_totem_id, repo_key
from .embed import text_hash
from .models import Calibration
from .profile import region_vectors, section_vectors
from .sources.canvas import Canvas, Section, read_canvas_script, sections
from .sources.gitx import read_repo
from .store import db

# The placement numbers; AUTOMATU_CALIBRATION points elsewhere, to try another
# embedding model without touching the live numbers (t-7a65a4d285).
CALIBRATION = Path(os.environ.get("AUTOMATU_CALIBRATION") or Path(__file__).resolve().parent / "calibration.json")


def plan_hash(sections: list[Section]) -> str:
    """A fingerprint of the plan's boxes and words, so a box added or reworded
    is noticed (t-5b98c27370)."""
    return text_hash("\n\x1f".join(s.address + "\n" + s.words for s in sections))


def head_of(repo: str) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()[:12]


def plan_of(binding: dict) -> list[Section]:
    script = read_canvas_script(binding["canvas"])
    return plan_sections(binding, sections(script), script)


def needs_map(binding: dict) -> str | None:
    """Why a bound repository needs a new map - a new commit, or its plan
    changed - or None when its newest map is current."""
    row = db().execute("SELECT head, plan_hash FROM map_run WHERE repo = %s ORDER BY made_at DESC, id DESC LIMIT 1",
                       (binding["repo"],)).fetchone()
    if not row:
        return "no map yet"
    if head_of(binding["repo"]) != row[0]:
        return "new commit"
    if plan_hash(plan_of(binding)) != row[1]:
        return "plan changed"
    return None


def calibrated() -> Numbers:
    """The calibrated numbers, or an error saying calibration has not been run
    (t-1cf7bb7eb7)."""
    try:
        text = CALIBRATION.read_text(encoding="utf-8")
    except OSError:
        raise RuntimeError("no calibration.json yet: run the calibration before placing code")
    c = load_calibration(text)
    if c.model != (model := settings.get("model")):
        # Scores from two models live in different ranges: numbers from one never place another's vectors (t-ca3943cad2).
        raise RuntimeError(f"calibration.json was calibrated on {c.model}, but AutomatU embeds with {model}: "
                           "calibrate this model first (automatu calibrate --write)")
    v = Vote(top=c.vote.top, min_votes=c.vote.minVotes, share=c.vote.share) if c.vote else None
    return Numbers(min_score=c.minScore, min_margin=c.minMargin, overlap=c.overlap, max_shared=c.maxShared, vote=v)


def load_calibration(text: str) -> Calibration:
    """calibration.json checked as it is loaded: a missing, misspelled or
    out-of-range field stops here, named (t-e7dd1752e3)."""
    try:
        return Calibration.model_validate_json(text)
    except ValidationError as e:
        where = "; ".join(f"{'.'.join(str(x) for x in err['loc']) or 'the file'}: {err['msg']}" for err in e.errors())
        raise RuntimeError("calibration.json is not as it must be - " + where) from None


def make_map(dir: str, numbers: Numbers | None = None) -> dict:
    numbers = numbers or calibrated()
    key = repo_key(dir)
    b = binding_of(key)
    if not b:
        raise RuntimeError(key + " is not bound to a canvas: automatu bind <repo> <canvas>")
    repo = read_repo(key)
    script = read_canvas_script(b["canvas"])
    remember_totem_id(b, script)
    # Only the plan totem's boxes, when the binding names one (t-ea1ec85327) -
    # found by the totem's lasting id, so a renamed totem stays the plan.
    canvas = Canvas(name=b["canvas"], sections=plan_sections(b, sections(script), script))
    if not canvas.sections:
        raise RuntimeError("the plan " + str(b.get("plan") or b["totem"]) + " has no boxes on the canvas " + b["canvas"])
    rv, made_r = region_vectors(repo, key)
    sv, made_s = section_vectors(canvas)
    places = place_regions(rv, sv, numbers, neighbours_of(repo.regions, repo.uses))
    placed = sum(1 for p in places if p.sections)
    addresses = [s.address for s in canvas.sections]

    conn = db()
    with conn.transaction():
        run_id, made_at = conn.execute(
            "INSERT INTO map_run (repo, canvas, head, model, min_score, min_margin, overlap, regions, placed, sections, plan_hash) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, made_at",
            (key, b["canvas"], repo.head, settings.get("model"), numbers.min_score, numbers.min_margin, numbers.overlap, len(places), placed, addresses,
             plan_hash(canvas.sections))).fetchone()
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO placement (run_id, region, section, sections, near, best, score, margin) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                [(run_id, p.region, p.section, p.sections, p.near, p.best, p.score, p.margin) for p in places])
    return {"run": run_id, "made_at": made_at, "repo": key, "canvas": b["canvas"], "head": repo.head,
            "regions": len(places), "placed": placed, "sections": addresses, "places": places, "embedded": made_r + made_s}


def latest_map(dir: str) -> dict | None:
    """The newest snapshot of a repository's map, as it was made."""
    return _map(repo_key(dir), None)


def map_by_id(dir: str, run: int) -> dict | None:
    """One snapshot of a repository's map, by its run id - an earlier map, as
    it was made (t-25f10ce5fd)."""
    return _map(repo_key(dir), run)


def _map(key: str, run: int | None) -> dict | None:
    if run is None:
        cur = db().execute("SELECT * FROM map_run WHERE repo = %s ORDER BY made_at DESC, id DESC LIMIT 1", (key,))
    else:
        cur = db().execute("SELECT * FROM map_run WHERE repo = %s AND id = %s", (key, run))
    row = cur.fetchone()
    if not row:
        return None
    run = dict(zip([d.name for d in cur.description], row))
    places = [dict(zip(("region", "section", "sections", "near", "best", "score", "margin"), r)) for r in db().execute(
        "SELECT region, section, sections, near, best, score, margin FROM placement WHERE run_id = %s ORDER BY region", (run["id"],))]
    return {"run": run, "places": places}


def mapped_repos() -> list[dict]:
    """Every repository with a map, with its newest run - for the map view."""
    cur = db().execute("SELECT DISTINCT ON (repo) repo, canvas, id, head, made_at, regions, placed FROM map_run ORDER BY repo, made_at DESC, id DESC")
    names = [d.name for d in cur.description]
    return [dict(zip(names, r)) for r in cur]
