"""Which commands a desk's agent runs without asking (29 Nov): only those that
read files inside the desk's granted folders. Made-up folders in a temp
directory; nothing is run."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from automatu.shell_reads import judge

# Desk agents run on Windows: PowerShell paths, drives and Git Bash's /e/... are
# judged as Windows reads them, so those tests run there; CI on Linux runs the rest.
windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows paths: desk agents run on Windows")


@pytest.fixture
def places(tmp_path):
    work = tmp_path / "Project X"
    (work / ".git").mkdir(parents=True)
    (work / "src").mkdir()
    desk = tmp_path / "desk"
    desk.mkdir()
    other = tmp_path / "Other"
    other.mkdir()
    return work, desk, other


def bash(path: Path) -> str:
    """A Windows path as Git Bash writes it: /e/Coding CLI/..."""
    p = path.resolve().as_posix()
    return "/" + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ":" else p


def ok(cmd, places, shells=("bash",), cwd=None):
    work, desk, _ = places
    return judge(cmd, [desk, work], cwd or desk, shells)


@pytest.mark.parametrize("cmd", [
    'cd "{w}" && grep -rn "def judge" automatu/ | head -40',
    'cd "{w}" && ls -la src && wc -l src/*.py',
    'cd "{w}" && head -n 20 README.md; tail -5 README.md 2>/dev/null',
    'cd "{w}" && git log -n 15 --date=iso --pretty=format:"%h %ad %s" 2>&1; git status --short',
    'cd "{w}" && git show --stat 796ac8b | head -40 && git diff HEAD~1 -- src',
    'cd "{w}" && sed -n 1,80p src/a.py | grep -v "x"',
    'cd "{w}" && find src -name "*.py" -type f | sort | uniq -c',
    'cd "{w}" && (ls src; cat README.md) | head',
    'cd "{w}" && rg -n "Refuse" -g "*.py"',
    'ls "{w}/src"',
    'grep -n "def " "{w}/src/a.py" # look at the functions',
    'cd "{w}" && echo "== X" && cat -n src/a.py',
])
def test_a_command_that_only_reads_inside_the_granted_folders_runs_without_asking(places, cmd):
    work = places[0]
    good, why = ok(cmd.format(w=bash(work)), places)
    assert good, why


@pytest.mark.parametrize("cmd, why", [
    ('cd "{w}" && rm -rf src', "rm"),
    ('cd "{w}" && echo hi > notes.txt', "writes into a file"),
    ('cd "{w}" && sed -i "s/a/b/" src/a.py', "sed -i"),
    ('cd "{w}" && sort -o out.txt src/a.py', "-o"),
    ('cd "{w}" && find src -name "*.py" -exec rm {{}} ;', "braces"),
    ('cd "{w}" && find src -delete', "find -delete"),
    ('cd "{w}" && git diff --output=patch.txt', "--output"),
    ('cd "{w}" && git branch new-branch', "makes a branch"),
    ('cd "{w}" && git push', "git push"),
    ('cd "{w}" && pip install requests', "pip"),
    ('cd "{w}" && npm install', "npm"),
    ('curl -sSfL -o proxy.exe https://storage.googleapis.com/x', "curl"),
    ('gcloud iam workload-identity-pools list', "gcloud"),
    ('cd "{w}" && ./cloud-sql-proxy.exe x', "cloud-sql-proxy"),
    ('cd "{w}" && cat .env', "secret"),
    ('cd "{w}" && grep -rn "DATABASE_URL" src', "secret"),
    ('cd "{w}" && cat src/server.pem', "secret"),
    ('cd "{o}" && grep -rn foo .', "leaves the desk's folders"),
    ('cd "{w}" && cat ../Other/notes.txt', "outside"),
    ('cat /etc/passwd', "outside"),
    ('cd "{w}" && cat ~/.ssh/id_rsa', "home"),
    ('cd "{w}" && cat $HOME/x', "variable"),
    ('cd "{w}" && cat "$(ls)"', "variable"),
    ('cd "{w}" && cat `ls`', "command substitution"),
    ('cd "{w}" && python - <<PY\nprint(1)\nPY', "here-document"),
    ('cd "{w}" && sleep 100 &', "background"),
    ('export X=1; cd "{w}" && ls', "export"),
    ('X=1 ls "{w}"', "variable"),
    ('cd "{w}" && ls | xargs rm', "xargs"),
    ('cd "{w}" && ls; rm src/a.py', "rm"),
    ('cd /nowhere-at-all; cat README.md', "outside"),
    ('cd "{w}" && cat src/../../Other/x', "outside"),
    ('cd "{w}" && cat ../*/x', "climb"),
    ('cd "{w}" && grep -f /etc/hosts src/a.py', "outside"),
    ('cd "{w}" && rg --pre ./evil "x"', "--pre"),
    ('cd "{w}" && tree -o out.txt', "-o"),
    ('cd "{w}" && uniq src/a.py out.txt', "written"),
    ('cd "{w}" && git -c core.pager=evil log', "-c"),
    ('cd "{w}" && git diff --no-index /etc/passwd src/a.py', "--no-index"),
])
def test_writes_installs_downloads_the_cloud_secrets_and_paths_outside_still_ask(places, cmd, why):
    work, _, other = places
    good, said = ok(cmd.format(w=bash(work), o=bash(other)), places)
    assert not good, f"let through: {cmd}"


def test_a_relative_path_counts_only_from_a_folder_known_for_sure(places):
    work, desk, _ = places
    w = bash(work)
    assert not judge("cat src/a.py", [desk, work], None, ("bash",))[0], "no folder to start from"
    # a cd that may fail leaves the folder before it in play: ; carries on either way
    assert not judge(f'cd "{w}/missing" ; cat ../../../x', [desk, work], desk, ("bash",))[0]
    assert judge(f'cd "{w}" || cd "{w}/src"; ls', [desk, work], desk, ("bash",))[0]
    # a cd inside a subshell does not move the command after it
    assert not judge(f'(cd "{w}") && cat src/../../x', [desk, work], desk, ("bash",))[0]


def test_git_reads_only_a_repository_inside_the_granted_folders(places, tmp_path):
    work, desk, other = places
    (other / ".git").mkdir()
    inner = other / "sub"
    inner.mkdir()
    # granted a folder inside someone else's repository: git would read its whole history
    assert not judge(f'cd "{bash(inner)}" && git log', [desk, inner], desk, ("bash",))[0]
    assert not judge(f'git -C "{bash(other)}" log', [desk, work], desk, ("bash",))[0]
    assert judge(f'git -C "{bash(work)}" log --oneline -5', [desk, work], desk, ("bash",))[0]


@windows_only
def test_powershell_reads_pass_and_its_own_tricks_ask(places):
    work, desk, _ = places
    w = str(work.resolve())
    ps = ("powershell",)
    assert judge(f'Get-ChildItem -Path "{w}\\src" -Recurse -Filter *.py', [desk, work], desk, ps)[0]
    assert judge(f'cd "{w}"; Get-Content src\\a.py -TotalCount 40 2>$null', [desk, work], desk, ps)[0]
    assert judge(f'Select-String -Pattern "def " -Path "{w}\\src\\a.py"', [desk, work], desk, ps)[0]
    for bad in ['Get-ChildItem env:', 'Get-Content HKLM:\\SOFTWARE\\x', f'Remove-Item "{w}\\src" -Recurse',
                f'Get-Content "{w}\\a.txt" | Set-Content "{w}\\b.txt"', 'Invoke-WebRequest https://x.test',
                f'cd "{w}"; cat "C:\\Windows\\win.ini"', f'cat "{w}\\a.txt",C:\\Windows\\win.ini',
                f'Get-ChildItem "{w}" | ForEach-Object {{ Remove-Item $_ }}', f'Get-Content "{w}\\$env:X"']:
        assert not judge(bad, [desk, work], desk, ps)[0], bad


@windows_only
def test_a_command_from_a_shell_not_named_must_pass_as_both(places):
    """agy names no shell: a backslash means something else in each."""
    work, desk, _ = places
    w = str(work.resolve())
    assert judge(f'cd "{w}" && grep -n foo src/a.py', [desk, work], desk)[0], "a quoted Windows path reads the same in both"
    assert not judge(f'cd "{bash(work)}" && grep -n foo src/a.py', [desk, work], desk)[0], \
        "/c/... is a folder on drive C's root to PowerShell"
    # in Bash \( escapes; in PowerShell the parenthesis would run a command
    assert not judge(f'cd "{w}" && find src -name x \\( -o \\)', [desk, work], desk)[0]


def test_the_shell_is_read_from_the_tool_name_claudes_adapter_sends():
    """30 Nov, live: Claude's ACP adapter names a built-in tool in the request's
    name and sends no _meta for it, so a Bash read was judged as PowerShell too."""
    from types import SimpleNamespace as NS

    from automatu.shell_reads import shells_of
    assert shells_of(NS(name="Bash", field_meta=None)) == ("bash",)
    assert shells_of(NS(name="PowerShell", field_meta=None)) == ("powershell",)
    assert shells_of(NS(name=None, field_meta={"claudeCode": {"toolName": "Bash"}})) == ("bash",)
    assert shells_of(NS(name="run_command", field_meta=None)) == ("bash", "powershell"), "agy names no shell"


def test_when_it_cannot_read_the_command_it_asks(places):
    for cmd in ["", "   ", 'cat "unclosed', "ls )", "x" * 5000, "ls && ", "| ls"]:
        assert not ok(cmd, places)[0], repr(cmd[:20])
