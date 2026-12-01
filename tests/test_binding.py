import subprocess

import pytest

from automatu.sources.canvas import sections

SCRIPT = '<Canvas name="P"><Totem name="Plan"><Area name="1. Read"/><Area name="2. Show"/></Totem><Totem name="Rules"><Area name="Code is truth"/></Totem></Canvas>'
ok = lambda canvas: None
has = lambda canvas: SCRIPT


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return str(tmp_path)


def test_a_repository_is_one_key_however_written(store, repo):
    from automatu.binding import repo_key
    k = repo_key(repo)
    assert repo_key(repo + "/") == k and "\\" not in k


def test_bind_once_and_again_to_the_same_canvas_changes_nothing(store, repo):
    from automatu.binding import bind, binding_of
    assert bind(repo, "Plan A", check=ok)["changed"] is True
    assert bind(repo, "Plan A", check=ok)["changed"] is False
    assert binding_of(repo)["canvas"] == "Plan A"


def test_a_second_canvas_is_refused_unless_replaced(store, repo):
    from automatu.binding import bind, repo_key, repos_of
    bind(repo, "Plan A", check=ok)
    with pytest.raises(ValueError, match="already bound to the canvas Plan A"):
        bind(repo, "Plan B", check=ok)
    assert bind(repo, "Plan B", check=ok, replace=True)["was"] == "Plan A"
    assert repo_key(repo) in repos_of("Plan B")
    assert repo_key(repo) not in repos_of("Plan A")


def test_a_canvas_that_does_not_exist_is_not_bound(store, repo):
    from automatu.binding import bind, binding_of

    def missing(_):
        raise RuntimeError("no such canvas")

    with pytest.raises(RuntimeError, match="no such canvas"):
        bind(repo, "Nope", check=missing)
    assert binding_of(repo) is None


def test_naming_the_plan_totem_limits_the_sections(store, repo):
    from automatu.binding import bind, binding_of, plan_sections
    bind(repo, "P", check=has)
    with pytest.raises(ValueError, match="no totem named Nope"):
        bind(repo, "P", totem="Nope", check=has)
    assert bind(repo, "P", totem="Plan", check=has)["changed"] is True
    b = binding_of(repo)
    assert b["totem"] == "Plan"
    assert [s.name for s in plan_sections(b, sections(SCRIPT))] == ["1. Read", "2. Show"]
    assert len(plan_sections({"totem": None}, sections(SCRIPT))) == 3, "no totem named: every box"
    with pytest.raises(ValueError, match="pass replace"):
        bind(repo, "P", totem="Rules", check=has)


def test_a_folder_that_is_not_a_repository_is_refused(tmp_path):
    from automatu.binding import repo_key
    with pytest.raises(ValueError, match="not a git repository"):
        repo_key(str(tmp_path))


def test_a_renamed_plan_totem_stays_the_plan_by_its_lasting_id():
    from automatu.binding import plan_sections, plan_totem
    from automatu.sources.canvas import sections
    script = ('<Canvas name="C"><Totem id="tm-0000000001" name="Plan, renamed"><Area name="1. Read"/></Totem>'
              '<Totem id="tm-0000000002" name="Rules"><Area name="Code is truth"/></Totem></Canvas>')
    b = {"repo": "r", "canvas": "C", "totem": "Plan", "totem_id": "tm-0000000001"}
    assert plan_totem(b, script) == "Plan, renamed"
    assert [s.name for s in plan_sections(b, sections(script), script)] == ["1. Read"]
    assert plan_totem({**b, "totem_id": None}, script) == "Plan", "with no id it is found by its name, as before"


# Totems labelled as one plan (t-6270f1ab54): <Totem plan="..."> as NoteX writes it (NoteX 48e41d3).
LABELLED = ('<Canvas name="L">'
            '<Totem id="tm-0000000001" name="Build Plan" plan="Alpha"><Area name="1. Read"/>'
            '<SubTotem name="Cloud"><Area name="2. Deploy"/></SubTotem></Totem>'
            '<Totem id="tm-0000000002" name="Build Plan 2" plan="alpha"><Area name="3. Settings"/></Totem>'
            '<Totem id="tm-0000000003" name="How it works"><Area name="Explained"/></Totem>'
            '<Totem id="tm-0000000004" name="Beta plan" plan="Beta"><Area name="1. Other repo"/></Totem></Canvas>')
UNLABELLED = LABELLED.replace(' plan="Alpha"', '')


def test_the_plan_label_on_a_totem_is_read_as_noteX_writes_it():
    from automatu.sources.canvas import totem_plans
    assert totem_plans(LABELLED) == {"Build Plan": "Alpha", "Build Plan 2": "alpha", "Beta plan": "Beta"}
    assert totem_plans('<Canvas name="x"><Totem name="T" plan="  "><Area name="a"/></Totem></Canvas>') == {}, "an empty label is none"


def test_every_totem_labelled_with_the_plan_is_one_plan_for_placing_code():
    from automatu.binding import plan_name, plan_sections, plan_totems
    b = {"repo": "r", "canvas": "L", "totem": "Build Plan", "totem_id": "tm-0000000001", "plan": None}
    assert plan_name(b, LABELLED) == "Alpha", "the plan totem's own label names the plan"
    assert plan_totems(b, LABELLED) == {"Build Plan", "Build Plan 2"}, "labels match whatever their case"
    names = [s.name for s in plan_sections(b, sections(LABELLED), LABELLED)]
    assert names == ["1. Read", "2. Deploy", "3. Settings"], "the sub-totem's boxes and the second totem's, never another plan's"
    # the plan totem not labelled yet: the binding's own plan name joins the labelled ones to it
    assert plan_totems(b, UNLABELLED) == {"Build Plan"}, "no label anywhere it is part of: as before"
    assert plan_totems({**b, "plan": "Alpha"}, UNLABELLED) == {"Build Plan", "Build Plan 2"}
    # a plan with no plan totem: only the labelled totems
    assert plan_totems({**b, "totem": None, "totem_id": None, "plan": "Beta"}, LABELLED) == {"Beta plan"}
    assert plan_totems({**b, "totem": None, "totem_id": None, "plan": None}, LABELLED) is None, "nothing named: every box"


def test_bind_names_a_plan_and_keeps_its_totem(store, repo):
    from automatu.binding import bind, binding_history, binding_of, repo_key
    lab = lambda canvas: LABELLED
    assert bind(repo, "L", totem="Build Plan", check=lab)["changed"] is True
    r = bind(repo, "L", plan="Alpha", check=lab)
    assert r["changed"] is True and r["totem"] == "Build Plan" and r["plan"] == "Alpha", "naming a plan needs no replace"
    assert bind(repo, "L", plan="Alpha", check=lab)["changed"] is False
    b = binding_of(repo)
    assert (b["totem"], b["plan"]) == ("Build Plan", "Alpha")
    assert [x["plan"] for x in binding_history(repo_key(repo))] == [None, "Alpha"], "the plan is kept in the binding log"
    with pytest.raises(ValueError, match="pass replace"):
        bind(repo, "L", plan="Beta", check=lab)
    with pytest.raises(ValueError, match='no totem on the canvas L is labelled plan="Gamma"'):
        bind(repo, "L", plan="Gamma", check=lab, replace=True)
    assert bind(repo, "L", plan="Beta", check=lab, replace=True)["totem"] is None, "replaced: only the plan named"


def test_the_plan_in_time_and_the_boxes_answer_follow_every_totem_of_the_plan():
    from automatu.timeline import _plan_boxes
    boxes = _plan_boxes(LABELLED, "Build Plan")
    assert [a.split(" > ")[-1] for a in boxes] == ["1. Read", "2. Deploy", "3. Settings"]
    assert len(_plan_boxes(UNLABELLED, "Build Plan", "Alpha")) == 3
    assert len(_plan_boxes(LABELLED, None)) == 5, "no plan totem and no plan: every box"
