"""The workflow put into a project, the sample project and the doctor, with a
stand-in for NoteX that keeps canvases in a folder of the test's own."""
from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from automatu import commands, doctor, project, sample, servers, settings


class Out:
    def __init__(self, yes=True):
        self.yes, self.lines, self.asked, self.typed = yes, {}, [], ""

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, text)

    def ask(self, question):
        self.asked.append(question)
        return self.yes

    def next(self, typed):
        self.typed = typed


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """NoteX and the bindings in memory, and a GitX that holds only its skill."""
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(tmp_path / "settings.json"))
    for name in ("AUTOMATU_HOME", "GITX_DIR", "AUTOMATU_STUDIO"):
        monkeypatch.delenv(name, raising=False)
    settings.save(home=str(tmp_path / "home"))
    skill = Path(settings.get("gitx")) / "skills" / "gitx-workflow"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("how to work")
    w = type("Pc", (), {"canvases": {}, "scripts": [], "bound": {}, "folder": str(tmp_path / "canvases"), "up": {"studio", "notex", "ollama"}, "patch": monkeypatch})
    Path(w.folder).mkdir()

    def api(id, method, route, body=None):
        if route == "/api/state":
            return {"workspace": w.folder}
        if route == "/api/fabrics":
            return {"fabrics": [{"name": n} for n in w.canvases]}
        if route == "/api/scripts":
            ET.fromstring(body["script"])
            w.scripts.append(body["script"])
            return {"entry": {"status": "written"}}
        name = route.split("/")[3].replace("%20", " ")
        assert (Path(w.folder) / name / "fabric.json").is_file() and method == "PUT" and body == {"on": True}
        w.canvases[name] = [*w.canvases.get(name, []), route.split("/")[4]]
        return {}
    monkeypatch.setattr(servers, "engine_api", api)
    monkeypatch.setattr(servers, "look", lambda: {s.id: servers.Seen(running=s.id in w.up) for s in servers.SERVERS})
    monkeypatch.setattr(servers, "comes_with_studio", lambda id: False)
    monkeypatch.setattr(project, "bound", lambda folder: w.bound.get(str(folder)))

    def bind(folder, canvas, totem, replace):
        w.bound[folder] = {"canvas": canvas, "totem": totem}
    monkeypatch.setattr("automatu.binding.bind", bind)
    monkeypatch.setattr("automatu.store.migrate", lambda: None)
    return w


# ------------------------------------------------------------------ init

def test_a_project_gets_what_it_lacks_and_keeps_what_it_had(pc, tmp_path):
    shop = tmp_path / "My Shop"
    shop.mkdir()
    (shop / "CLAUDE.md").write_bytes(b"# Mine\r\nkeep this")
    (shop / ".gitignore").write_text("build/\n")
    out = Out(yes=False)
    assert not commands.run(f"/init {shop}", out) and sorted(p.name for p in shop.iterdir()) == [".gitignore", "CLAUDE.md"]
    assert "It adds a Git repository, the rules for agents in AGENTS.md" in out.asked[0] and "a canvas called My Shop?" not in out.asked[0]
    out = Out()
    assert commands.run(f"/init {shop}", out) and out.lines["end"][0] == "on"
    assert (shop / "CLAUDE.md").read_bytes() == b"# Mine\r\nkeep this\r\n\r\n" b"@AGENTS.md\r\n"
    assert (shop / "GEMINI.md").read_bytes() == b"@AGENTS.md\n"
    assert (shop / ".gitignore").read_text().startswith("build/\n\n# GitX") and "!.gitx/commits/" in (shop / ".gitignore").read_text()
    rules = (shop / "AGENTS.md").read_text(encoding="utf-8")
    assert rules.startswith("# My Shop\n") and "**My Shop Build Plan**" in rules and "{" not in rules
    assert all((shop / s / "gitx-workflow" / "SKILL.md").is_file() for s in project.SKILLS) and (shop / ".git").is_dir()
    assert pc.bound == {str(shop): {"canvas": "My Shop", "totem": "My Shop Build Plan"}} and len(pc.scripts) == 2
    assert pc.canvases == {"My Shop": ["agent", "history"]}, "without its history no box is ever found behind"
    before = {f: f.read_bytes() for f in shop.rglob("*") if f.is_file()}
    out = Out()
    assert commands.run(f"/init {shop}", out) and not out.asked and "has it all already" in out.lines["end"][1]
    assert before == {f: f.read_bytes() for f in shop.rglob("*") if f.is_file()}


def test_one_that_stops_half_way_goes_on_from_there(pc, tmp_path):
    shop = tmp_path / "Shop"
    shop.mkdir()
    pc.patch.setattr(project, "write", lambda script: (_ for _ in ()).throw(RuntimeError("NoteX did not write the canvas: busy")))
    out = Out()
    assert not commands.run(f"/init {shop}", out) and out.lines["canvas"] == ("off", "NoteX did not write the canvas: busy")
    assert "adds the rest" in out.lines["end"][1] and not pc.bound


def test_a_canvas_somebody_has_is_never_written_on(pc, tmp_path):
    shop = tmp_path / "Shop"
    shop.mkdir()
    pc.canvases["Shop"] = ["agent"]
    assert commands.run(f"/init {shop}", Out()) and pc.bound[str(shop)]["canvas"] == "Shop Plan"
    assert all('<Canvas name="Shop Plan">' in s for s in pc.scripts)
    pc.bound.clear()
    out = Out()
    assert not commands.run(f"/init {shop}", out) and "canvases called Shop and Shop Plan already" in out.lines["failed"][1]


def test_names_with_signs_of_their_own_still_make_a_script_that_reads(tmp_path):
    names = project.names_for(tmp_path / "Tea & {Co}")
    assert names["canvas"] == "Tea & Co"
    for file in ("canvas.xml", "works.xml", "sample.xml"):
        assert ET.fromstring(project.filled(file, names)).get("name") == "Tea & Co"
    assert "**Tea & Co**" in project.filled("agents.md", names)


def test_the_whole_home_folder_is_no_project(pc, tmp_path):
    for folder in (Path.home(), Path(Path.home().anchor)):
        with pytest.raises(RuntimeError, match="not a project's folder"):
            project.place(str(folder))
    with pytest.raises(RuntimeError, match="there is no folder"):
        project.place(str(tmp_path / "nowhere"))


def test_before_canvases_have_a_folder_it_says_to_choose_one(pc, tmp_path):
    pc.up.remove("notex")
    out = Out()
    assert not commands.run(f"/init {tmp_path}", out) and out.lines["wrong"][1] == commands.CHOOSE and out.typed == "/open canvasx"


# ------------------------------------------------------------------ the sample

def test_the_samples_code_does_what_its_boxes_say(tmp_path):
    made = {}
    for c in (*sample.BUILT, sample.LATER):
        for name, text in c.files.items():
            exec(compile(text, name, "exec"), made)
            (tmp_path / Path(name).name).write_text(text, encoding="utf-8")
    assert made["find_tea"]("gre") == "green" and made["find_tea"]("x") is None and made["how_to_make"]("green").endswith("80 degrees")
    assert "peppermint" in made["close_to"]("mint")
    diary = tmp_path / "diary"
    assert made["cups"](diary) == []
    made["pour"](diary, "green")
    made["pour"](diary, "white")
    assert made["on_day"](diary, made["cups"](diary)[0]["at"][:10]) == 2
    for text in (sample.SLEEPS, sample.BY_CLOCK):
        run = subprocess.run([sys.executable, "-c", text + "\ncountdown(1 / 60, print)"], capture_output=True, text=True, timeout=20)
        assert run.stdout.split()[0] == "0:01", run.stderr


def test_the_box_left_behind_is_told_also_when_a_running_automatu_found_it_first(pc, tmp_path):
    folder = tmp_path / "home" / "sample" / sample.NAME
    pc.patch.setattr(project, "lacking", lambda folder, texts: [])
    pc.patch.setattr(project, "bound", lambda folder: {"canvas": sample.NAME})
    pc.patch.setattr(project, "git", lambda *a: "")
    pc.patch.setattr(sample, "_commit", lambda *a: "aaaaaaa")
    pc.patch.setattr(sample, "_tick", lambda *a: None)
    pc.patch.setattr("automatu.maps.make_map", lambda f: {"repo": f, "placed": 12, "regions": 12})
    pc.patch.setattr("automatu.notices.refresh", lambda repo: {"added": 0, "closed": 0})
    pc.patch.setattr("automatu.notices.notices", lambda repo: {"count": 1})
    assert sample.make(lambda *a: None) == {"folder": folder, "map": {"repo": str(folder), "placed": 12, "regions": 12, "behind": 1}}


def test_a_sample_that_stopped_half_way_goes_on_from_there(pc, tmp_path):
    folder, maps, breaks = tmp_path / "home" / "sample" / sample.NAME, [], ["GitX", "Ollama"]

    def lacking(folder, scripts):
        def begin():
            project.git(folder, "init", "--quiet")
            (folder / "AGENTS.md").write_text("rules")
            pc.bound[str(folder)] = {"canvas": sample.NAME, "totem": "Tea Timer Build Plan"}
            return "made"
        return [] if str(folder) in pc.bound else [project.Step("canvas", "", begin)]

    def node(script, *a, given=None):
        if sample.BUILT[1].thoughts[0]["text"] in (given or "") and "GitX" in breaks:
            breaks.remove("GitX")
            raise RuntimeError("GitX did not take it")
        return '{"ok": true, "thoughts": [{"id": "t-1"}]}'

    def make_map(f):
        if "Ollama" in breaks:
            breaks.remove("Ollama")
            raise RuntimeError("Ollama is not answering")
        maps.append(f)
        return {"repo": f, "placed": 12, "regions": 12}
    pc.patch.setattr(project, "lacking", lacking)
    pc.patch.setattr(sample, "_node", node)
    pc.patch.setattr(sample, "_tick", lambda *a: None)
    pc.patch.setattr(sample.time, "sleep", lambda s: None)
    pc.patch.setattr("automatu.maps.make_map", make_map)
    pc.patch.setattr("automatu.maps.latest_map", lambda f: maps[-1] if maps else None)
    pc.patch.setattr("automatu.notices.refresh", lambda repo: None)
    pc.patch.setattr("automatu.notices.notices", lambda repo: {"count": 1})
    for said in ("GitX did not take it", "Ollama is not answering"):
        out = Out()
        assert not commands.run("/init sample", out) and out.lines["failed"][1] == said and "end" not in out.lines
    out = Out()
    assert commands.run("/init sample", out) and "One box is behind" in out.lines["end"][1]
    subjects = project.git(folder, "log", "--reverse", "--format=%s").splitlines()
    assert subjects == [sample.RULES, *(c.subject for c in (*sample.BUILT, sample.LATER))], "each once, in order"
    out = Out()
    assert commands.run("/init sample", out) and "there already" in out.lines["end"][1] and len(maps) == 1


def test_a_canvas_stays_inside_the_folder_of_canvases(pc):
    for name in ("..", "", "a/b", "..\\up", "C:x", "nul", "COM1.x", "Shop."):
        with pytest.raises(ValueError, match="cannot be called"):
            project.make_canvas(name)
    assert not list(Path(pc.folder).iterdir())
    project.make_canvas("Console")
    assert "Console" in pc.canvases
    assert project.names_for(Path("Shop .."))["canvas"] == "Shop"


def test_the_samples_steps_are_ticked_with_the_commit_of_each_box(monkeypatch, tmp_path):
    names, wrote = project.names_for(tmp_path / sample.NAME), []
    whole = project.filled("sample.xml", names).replace("</Canvas>", "") + project.filled("works.xml", names).split("\n", 1)[1]
    monkeypatch.setattr("automatu.sources.canvas.read_canvas_script", lambda name: "<!-- said by NoteX -->\n" + whole.replace("<Totem ", '<Totem id="tm-1" '))
    monkeypatch.setattr(project, "write", wrote.append)
    sample._tick(names, ["aaaaaaa", "bbbbbbb", "ccccccc"])
    canvas = ET.fromstring(wrote[0])
    assert [t.get("name") for t in canvas] == ["Tea Timer Build Plan"] and canvas[0].get("id") == "tm-1"
    for box, sha in zip(canvas.iter("Area"), ("aaaaaaa", "bbbbbbb", "ccccccc")):
        steps = next(n for n in box if n.get("name") == "Steps").text.split("\n")
        assert len(steps) == 2 and all(s.startswith("- [x] ") and s.endswith(f"({sha})") for s in steps)


# ------------------------------------------------------------------ the doctor

def test_a_project_whose_canvas_keeps_no_history_is_told(monkeypatch, tmp_path):
    monkeypatch.setattr("automatu.binding.all_bindings", lambda: [{"repo": str(tmp_path / n).replace("\\", "/"), "canvas": n} for n in ("Kept", "Off", "Never", "Gone")])
    for n in ("Kept", "Off", "Never", "Gone"):
        (tmp_path / n).mkdir()
    monkeypatch.setattr(project, "canvases", lambda: {"Kept": {"history": {"on": True}}, "Off": {"history": {"on": False}}, "Never": {"history": None}})
    got = {name: (works, said) for name, works, said in doctor._projects(True)}
    assert got["Kept"][0] and "is gone" in got["Gone"][1] and all("keeps no history" in got[n][1] for n in ("Off", "Never"))


def test_the_doctor_tells_what_is_broken_from_what_is_only_stopped(pc):
    found = [("git", True, "2.56"), ("ragx", None, "stopped: /start ragx")]
    pc.patch.setattr(doctor, "checks", lambda: iter(found))
    out = Out()
    assert commands.run("/doctor", out) and out.lines["sum"] == ("on", "Everything that runs works. Not in use: ragx.")
    found.append(("notex", False, "no folder is chosen"))
    assert not commands.run("/doctor", out) and out.lines["sum"][1].startswith("notex needs a look")


def test_a_program_that_is_missing_is_not_said_to_be_only_stopped(pc):
    from automatu import connect, setup
    pc.patch.setattr(connect, "AGENTS", ())
    pc.patch.setattr(setup, "parts", lambda: (setup.Part("gitx", 5, lambda: (False, ""), None),))
    pc.patch.setattr(doctor, "_tools", lambda name: name)
    said = [f for f in doctor.checks() if f[0] == "gitx"]
    assert said == [("gitx", False, "not on this PC: /setup")]


def test_one_part_that_breaks_does_not_keep_the_doctor_from_the_others(pc):
    from automatu import connect, setup
    pc.up.add("database")
    pc.patch.setattr(setup, "parts", lambda: ())
    pc.patch.setattr(doctor, "_database", lambda: "answers")
    pc.patch.setattr(doctor, "_model", lambda: 1 / 0)
    pc.patch.setattr(doctor, "_tools", lambda name: name)
    pc.patch.setattr(connect, "has", lambda a: ["gitx"])
    pc.patch.setattr(connect, "gone", lambda a: "")
    pc.patch.setattr("automatu.binding.all_bindings", lambda: [{"repo": "C:/nowhere/Shop", "canvas": "Shop"}])
    got = {name: (works, said) for name, works, said in doctor.checks()}
    assert got["ollama"][0] is False and got["database"] == (True, "answers") and got["ragx"][0] is None
    assert got["Shop"] == (False, "its folder C:/nowhere/Shop is gone") and got["notex"] == (True, "it sees 0 canvases")
