"""Tests for the pre-commit, pre-push, CI, and showcase security wall
(t-98063763ac, t-32334b88e9, t-50716ff6ff).

Synthetic leak strings are assembled dynamically at runtime so this test file
itself never triggers `automatu check-secrets --all` when scanned as text.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from automatu.cli import main as cli_main
from automatu.security_wall import forbidden_path_reason, install_hooks, scan_repo, scan_text
from automatu.showcase import PASS_MARK, Scrubber, privacy_problems


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _init_temp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test Builder")
    _git(repo, "config", "user.email", "builder@example.com")
    (repo / "README.md").write_text("# Synthetic Repo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: initial synthetic commit")
    return repo


def test_scan_text_catches_pass_codes_credentials_and_pii_while_allowing_safe_fixtures():
    fake_pass = "AU-" + "9K4M" + "-" + "7P2Q"
    fake_phone = "+91 " + "91234" + " 56789"
    fake_email = "person" + "@" + "personal-mail.io"
    fake_user_path = "C:\\Users\\" + "realperson" + "\\secret.txt"
    fake_gh_tok = "ghp_" + ("A" * 38)
    fake_db = "postgresql://app:" + "RealProdPass99" + "@10.0.0.5:5432/prod"
    fake_bearer = "Authorization: Bearer " + ("Z9x8Y7w6V5u4T3s2R1q0P9o8N7m6")

    dirty = "\n".join([
        f"pass={fake_pass}",
        f"phone={fake_phone}",
        f"mail={fake_email}",
        f"path={fake_user_path}",
        f"gh={fake_gh_tok}",
        f"db={fake_db}",
        fake_bearer,
    ])
    rules = {f.rule for f in scan_text(dirty, "dirty.txt")}
    assert rules == {
        "real-pass-code",
        "personal-phone",
        "personal-email",
        "private-user-path",
        "api-token",
        "db-password",
        "bearer-token",
    }
    # Raw secret substrings must never be echoed in full inside formatted output
    formatted = "\n".join(f.format() for f in scan_text(dirty, "dirty.txt"))
    assert "7P2Q" not in formatted
    assert "RealProdPass99" not in formatted

    # Spaced, hyphenated, and leading-zero Indian phone formats are also caught (t-50716ff6ff)
    for variant in (
        "91234" + " " + "56789",
        "91234" + "-" + "56789",
        "0" + "91234" + "56789",
        "0" + "91234" + "-" + "56789",
    ):
        assert any(f.rule == "personal-phone" for f in scan_text(f"call {variant}", "phone.txt")), variant

    # Canonical placeholders, synthetic fixtures, and git SSH clone URLs pass cleanly
    clean = "\n".join([
        "placeholder AU-XXXX-XXXX and hint AU-7F4K-****",
        "thought t-9876543210 and int32 max 2147483647 and decimal 0.91234 56789",
        "synthetic someone@example.com, +91 98765 43210, 98765 43210, 98765-43210, 09876543210",
        "clone git@github.com:paveenpratheek/AutomatU.git or git@gitlab.com:org/repo.git",
        r"path C:\Users\me\data and /Users/runner/work",
        "postgresql://automatu:automatu@127.0.0.1:5433/automatu",
        "Authorization: Bearer YOUR_MAIN_AGENT_TOKEN",
    ])
    assert scan_text(clean, "clean.txt") == []
    # Plain git@... email without trailing ':' is still flagged
    assert any(f.rule == "personal-email" for f in scan_text("git" + "@personal-mail.io", "mail.txt"))


def test_forbidden_secret_filenames_are_blocked():
    assert forbidden_path_reason(".env") is not None
    assert forbidden_path_reason(".env.production") is not None
    assert forbidden_path_reason("scratch/cloud_secrets.json") is not None
    assert forbidden_path_reason("recruiter_passes.json") is not None
    assert forbidden_path_reason("secrets/tokens.json") is not None
    assert forbidden_path_reason("id_rsa.pem") is not None
    assert forbidden_path_reason(".env.example") is None
    assert forbidden_path_reason("pyproject.toml") is None


def test_staged_and_commit_range_scans_catch_deleted_history_leaks_and_gitx_thoughts(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    base_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

    # 1. Staged dirty file is caught before commit, while unstaged scratch is ignored
    (repo / "notes.txt").write_text("code=" + "AU-" + "9K4M" + "-" + "7P2Q\n", encoding="utf-8")
    assert scan_repo(repo, mode="staged") == []
    _git(repo, "add", "notes.txt")
    staged_hits = scan_repo(repo, mode="staged")
    assert any(h.rule == "real-pass-code" for h in staged_hits)

    # 2. If someone commits a phone leak and removes it in the next commit, range/pre-push STILL catches it!
    (repo / "notes.txt").write_text("call " + "+91 " + "94444" + " 55666\n", encoding="utf-8")
    _git(repo, "add", "notes.txt")
    _git(repo, "commit", "-m", "feat: accidentally committed phone")
    (repo / "notes.txt").write_text("call removed\n", encoding="utf-8")
    _git(repo, "add", "notes.txt")
    _git(repo, "commit", "-m", "fix: removed phone from head")

    assert scan_repo(repo, mode="all") == [], "HEAD tree itself is clean"
    range_hits = scan_repo(repo, mode="range", rev_range=f"{base_sha}..HEAD")
    assert any(h.rule == "personal-phone" for h in range_hits), "range scan catches the intermediate commit!"

    head_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    push_hits = scan_repo(
        repo,
        mode="pre-push",
        pre_push_lines=[f"refs/heads/main {head_sha} refs/heads/main {base_sha}"],
    )
    assert any(h.rule == "personal-phone" for h in push_hits)

    # 3. Missing remote_sha locally (e.g., history rewrite or GitHub web edit) MUST NOT pass silently (t-50716ff6ff)!
    unknown_remote_sha = "a" * 40
    rewritten_hits = scan_repo(
        repo,
        mode="pre-push",
        pre_push_lines=[f"refs/heads/main {head_sha} refs/heads/main {unknown_remote_sha}"],
    )
    assert any(h.rule == "personal-phone" for h in rewritten_hits)

    # 4. Invalid explicit --range MUST fail closed (raise RuntimeError, CLI exits 1)
    with pytest.raises(RuntimeError):
        scan_repo(repo, mode="range", rev_range=f"{unknown_remote_sha}..HEAD")
    assert cli_main(["check-secrets", "--repo", str(repo), "--range", f"{unknown_remote_sha}..HEAD"]) == 1

    # 5. GitX thought JSON with a leaked pass code is caught too
    tdir = repo / ".gitx" / "context" / "thoughts"
    tdir.mkdir(parents=True)
    (tdir / "t-123.json").write_text('{"text": "' + "AU-" + "6R3T" + "-" + '8V2W"}', encoding="utf-8")
    assert any(h.rule == "real-pass-code" for h in scan_repo(repo, mode="all"))


def test_install_hooks_and_cli_check_secrets_work_without_database(tmp_path: Path, monkeypatch):
    repo = _init_temp_repo(tmp_path)
    monkeypatch.setenv("AUTOMATU_DB_URL", "postgresql://automatu:automatu@127.0.0.1:1/unreachable")

    hooks = install_hooks(repo)
    assert len(hooks) == 2
    assert (repo / ".git" / "hooks" / "pre-commit").is_file()
    assert (repo / ".git" / "hooks" / "pre-push").is_file()

    assert cli_main(["check-secrets", "--repo", str(repo), "--all"]) == 0

    # Live pre-commit hook blocks a staged phone leak before any commit is created
    (repo / "leak.txt").write_text("91234" + "-" + "56789\n", encoding="utf-8")
    _git(repo, "add", "leak.txt")
    blocked = subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", "test: blocked by pre-commit"],
        capture_output=True, text=True,
    )
    assert blocked.returncode != 0
    assert "personal-phone" in blocked.stderr

    (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    _git(repo, "add", "-f", ".env")
    assert cli_main(["check-secrets", "--repo", str(repo), "--staged"]) == 1


def test_showcase_scrubs_and_refuses_real_pass_codes():
    leak_code = "AU-" + "8H3J" + "-" + "2K9P"
    s = Scrubber({"E:/Work/Project R": "Project R"})
    cleaned = s({"note": f"unlock with {leak_code} or AU-7F4K-****"})
    assert cleaned["note"] == f"unlock with {PASS_MARK} or AU-7F4K-****"
    assert privacy_problems({"canvases": ["Plan"], "answers": {"canvases": cleaned}}) == []

    raw_problems = privacy_problems({"canvases": ["Plan"], "answers": {"canvases": {"note": leak_code}}})
    assert any("demo pass code" in p for p in raw_problems)


def test_reviewed_history_exempts_only_the_named_commit_rule_and_file(tmp_path: Path):
    repo = _init_temp_repo(tmp_path)
    code = "AU-" + "Q" * 4 + "-" + "R" * 4  # built at run time, so this file holds no pass code
    (repo / "page.js").write_text(f"hint = 'e.g. {code}'\n", encoding="utf-8")
    _git(repo, "add", "page.js")
    _git(repo, "commit", "-m", "feat: a page")
    leaked = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                            capture_output=True, text=True).stdout.strip()
    (repo / "page.js").write_text("hint = 'e.g. AU-XXXX-XXXX'\n", encoding="utf-8")
    _git(repo, "commit", "-am", "fix: placeholder hint")
    assert [f.rule for f in scan_repo(repo, mode="range", rev_range="HEAD")] == ["real-pass-code"]

    # the owner revoked it: that rule, in that file, of that commit, is reviewed
    (repo / ".security-wall-reviewed").write_text(
        f"# pass revoked; only a history rewrite could remove it\n{leaked} real-pass-code page.js\n", encoding="utf-8")
    assert scan_repo(repo, mode="range", rev_range="HEAD") == []

    # the same code in any other commit or file is still refused
    (repo / "other.js").write_text(f"x = '{code}'\n", encoding="utf-8")
    _git(repo, "add", "other.js")
    _git(repo, "commit", "-m", "feat: another page")
    assert [(f.where.rsplit(":", 1)[-1], f.rule) for f in scan_repo(repo, mode="range", rev_range="HEAD")] == [
        ("other.js", "real-pass-code")]

    # a malformed line fails the scan instead of being skipped
    (repo / ".security-wall-reviewed").write_text(f"{leaked[:8]} real-pass-code page.js\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        scan_repo(repo, mode="range", rev_range="HEAD")


def test_antigravitys_signature_passes_and_every_other_google_address_is_refused():
    at = "@" + "google.com"           # put together here, so the wall does not find them in this file
    assert not scan_text(f"Co-Authored-By: Gemini (Antigravity) <noreply{at}>", "message")
    for who in ("a.person", "not-noreply", "noreply.person", "noreply+1"):
        assert [f.rule for f in scan_text(f"Co-Authored-By: Someone <{who}{at}>", "message")] == ["personal-email"], who
    assert [f.rule for f in scan_text(f"<noreply{at}> and <a.person{at}>", "message")] == ["personal-email"], "one that passes hides no other"
    assert scan_text(f"<noreply{at}.example.co>", "message")
