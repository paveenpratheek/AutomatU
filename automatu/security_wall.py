"""Pre-commit, pre-push, and CI secret and privacy wall (t-98063763ac,
t-32334b88e9).

Stops real AU-XXXX-XXXX demo pass codes, live credentials, personal email
addresses, phone numbers, and private OS home paths before a commit enters local
git history (`--staged`), before unpushed commits leave this PC (`--pre-push` /
`--range`), and on every push and pull request in GitHub Actions (`--all`),
using pure Python with zero external binaries (t-8b879ccd7f).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat
import subprocess
import sys

# Unambiguous 32-char pass alphabet used by automatu/passes.py; only literal
# placeholder AU-XXXX-XXXX is permitted in code, canvases, thoughts, or commits (t-32334b88e9).
REAL_PASS_RX = re.compile(
    r"\bAU-(?!XXXX-XXXX\b)[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}-[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}\b"
)

_PEM_KEY_RX = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")
_GCP_SA_RX = re.compile(r'"type"\s*:\s*"service_account"')
_API_TOKEN_RX = re.compile(
    r"\b(?:"
    r"AIza[0-9A-Za-z_-]{35}"
    r"|ya29\.[0-9A-Za-z_-]{24,}"
    r"|(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{36,}"
    r"|github_pat_[0-9A-Za-z_]{50,}"
    r"|sk-(?:proj-|ant-)[0-9A-Za-z_-]{20,}"
    r")\b"
)
_BEARER_RX = re.compile(r"(?i)Authorization[\"']?\s*:\s*[\"']?Bearer\s+([A-Za-z0-9._~+/-]{24,})")
_PG_URL_RX = re.compile(r"(?i)\bpostgresql(?:\+\w+)?://[^:/\s\"']+:([^@/\s\"']+)@")
_EMAIL_RX = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_PHONE_RX = re.compile(r"(?:\+91[\s-]?\d{5}[\s-]?\d{5}|(?<![\w-])[6-9]\d{9}(?![\w-]))")
_WIN_USER_RX = re.compile(r"(?i)\b[A-Z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/)([A-Za-z0-9][A-Za-z0-9._-]*)")
_MAC_USER_RX = re.compile(r"(?<![A-Za-z0-9_])/Users/([A-Za-z0-9][A-Za-z0-9._-]*)")

_FORBIDDEN_FILENAMES = (
    re.compile(r"(?i)(?:^|/)\.env(?:\.(?!example$|template$|sample$).+)?$"),
    re.compile(r"(?i)(?:^|/)tokens\.json$"),
    re.compile(r"(?i)(?:^|/).*secrets.*\.json$"),
    re.compile(r"(?i)(?:^|/).*passes.*\.json$"),
    re.compile(r"(?i)(?:^|/).*credentials.*\.json$"),
    re.compile(r"(?i)(?:^|/)\.tmp_sec_.*"),
    re.compile(r"(?i)\.(?:pem|key|p12|pfx)$"),
)

_SAFE_EMAIL_DOMAINS = frozenset({
    "example.com",
    "example.org",
    "example.net",
    "test.local",
    "localhost",
    "anthropic.com",
    "users.noreply.github.com",
})
_SAFE_PHONES = frozenset({"9876543210", "0000000000"})
_SAFE_OS_USERS = frozenset({"me", "someone", "user", "example", "public", "default", "runner"})
_SAFE_DB_PASSWORDS = frozenset({"automatu", "postgres", "test", "password", "pass"})
_SAFE_BEARER_PREFIXES = ("your_", "test", "fake", "example", "dummy", "token_")


@dataclass(frozen=True)
class Finding:
    where: str
    line: int
    rule: str
    detail: str

    def format(self) -> str:
        loc = f"{self.where}:{self.line}" if self.line > 0 else self.where
        return f"{loc} [{self.rule}] {self.detail}"


def _mask(secret: str) -> str:
    s = secret.strip()
    if len(s) <= 6:
        return "***"
    return f"{s[:3]}...{s[-2:]}"


def forbidden_path_reason(rel_path: str) -> str | None:
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    for rx in _FORBIDDEN_FILENAMES:
        if rx.search(norm):
            return f"secret or credential file must never be committed ({Path(norm).name})"
    return None


def scan_text(text: str, where: str) -> list[Finding]:
    """Scans text line by line and returns redacted findings (never printing raw secrets)."""
    out: list[Finding] = []
    has_gcp_sa = bool(_GCP_SA_RX.search(text) and '"private_key' in text)
    if has_gcp_sa:
        out.append(Finding(where, 1, "gcp-service-account-key", "contains a Google Cloud service-account JSON key"))

    for idx, line in enumerate(text.splitlines(), start=1):
        for m in REAL_PASS_RX.finditer(line):
            code = m.group(0)
            out.append(Finding(where, idx, "real-pass-code", f"real demo pass code {code[:7]}-**** (use AU-XXXX-XXXX)"))

        if _PEM_KEY_RX.search(line):
            out.append(Finding(where, idx, "private-key", "contains a PEM private key header"))

        for m in _API_TOKEN_RX.finditer(line):
            out.append(Finding(where, idx, "api-token", f"live API/cloud token ({_mask(m.group(0))})"))

        for m in _BEARER_RX.finditer(line):
            tok = m.group(1)
            if not tok.lower().startswith(_SAFE_BEARER_PREFIXES):
                out.append(Finding(where, idx, "bearer-token", f"hardcoded Bearer token ({_mask(tok)})"))

        for m in _PG_URL_RX.finditer(line):
            pw = m.group(1)
            if pw.lower() not in _SAFE_DB_PASSWORDS and not pw.startswith(("<", "{", "$")):
                out.append(Finding(where, idx, "db-password", f"database URL carries a non-placeholder password ({_mask(pw)})"))

        for m in _EMAIL_RX.finditer(line):
            domain = m.group(2).lower()
            if domain not in _SAFE_EMAIL_DOMAINS and not domain.endswith(".gserviceaccount.com"):
                out.append(Finding(where, idx, "personal-email", f"non-fixture email address (*@{domain})"))

        for m in _PHONE_RX.finditer(line):
            digits = re.sub(r"\D", "", m.group(0))
            if digits.startswith("91") and len(digits) == 12:
                digits = digits[2:]
            if digits not in _SAFE_PHONES:
                out.append(Finding(where, idx, "personal-phone", f"phone number ({_mask(m.group(0))})"))

        for rx in (_WIN_USER_RX, _MAC_USER_RX):
            for m in rx.finditer(line):
                uname = m.group(1)
                if uname.lower() not in _SAFE_OS_USERS:
                    out.append(Finding(where, idx, "private-user-path", f"OS user home path for '{uname}'"))

    return out


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _scan_gitx_thoughts(repo: Path) -> list[Finding]:
    findings: list[Finding] = []
    gitx = repo / ".gitx"
    if not gitx.is_dir():
        return findings
    for sub in ("thoughts", "context/thoughts"):
        folder = gitx / sub
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            rel = str(f.relative_to(repo)).replace("\\", "/")
            txt = f.read_text(encoding="utf-8", errors="ignore")
            findings.extend(scan_text(txt, rel))
    return findings


def _scan_commit_range(repo: Path, rev_spec: str) -> list[Finding]:
    """Scans every commit message AND every added/modified file blob across rev_spec,
    so a secret committed and deleted in a later commit is still caught before push."""
    findings: list[Finding] = []
    revs = _git(repo, "rev-list", rev_spec)
    if revs.returncode != 0:
        return findings
    for sha in [x.strip() for x in revs.stdout.splitlines() if x.strip()]:
        short = sha[:8]
        msg = _git(repo, "log", "-1", "--format=%B", sha).stdout
        findings.extend(scan_text(msg, f"commit:{short}:message"))
        changed = _git(repo, "diff-tree", "--root", "-r", "--no-commit-id", "--name-only", "--diff-filter=ACMR", sha)
        for rel in [x.strip() for x in changed.stdout.splitlines() if x.strip()]:
            if why := forbidden_path_reason(rel):
                findings.append(Finding(f"commit:{short}:{rel}", 0, "forbidden-file", why))
                continue
            blob = _git(repo, "show", f"{sha}:{rel}")
            if blob.returncode == 0 and "\x00" not in blob.stdout[:4096]:
                findings.extend(scan_text(blob.stdout, f"commit:{short}:{rel}"))
    return findings


def scan_repo(
    repo_dir: str | Path = ".",
    *,
    mode: str = "all",
    rev_range: str | None = None,
    pre_push_lines: list[str] | None = None,
) -> list[Finding]:
    """Runs the security wall on `repo_dir` in mode 'staged', 'range', 'pre-push', or 'all'."""
    repo = Path(repo_dir).resolve()
    findings: list[Finding] = []

    if mode == "staged":
        staged = _git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR")
        if staged.returncode != 0:
            raise RuntimeError(staged.stderr.strip() or "git diff --cached failed")
        for rel in [x.strip() for x in staged.stdout.splitlines() if x.strip()]:
            if why := forbidden_path_reason(rel):
                findings.append(Finding(rel, 0, "forbidden-file", why))
                continue
            blob = _git(repo, "show", f":{rel}")
            if blob.returncode == 0 and "\x00" not in blob.stdout[:4096]:
                findings.extend(scan_text(blob.stdout, rel))
        findings.extend(_scan_gitx_thoughts(repo))
        return findings

    if mode == "range":
        if not rev_range:
            raise ValueError("--range requires a git revision range (e.g. origin/main..HEAD)")
        findings.extend(_scan_commit_range(repo, rev_range))
        findings.extend(_scan_gitx_thoughts(repo))
        return findings

    if mode == "pre-push":
        zero = "0" * 40
        lines = pre_push_lines if pre_push_lines is not None else sys.stdin.read().splitlines()
        scanned_any = False
        for raw in lines:
            parts = raw.strip().split()
            if len(parts) != 4:
                continue
            _local_ref, local_sha, _remote_ref, remote_sha = parts
            if local_sha == zero:
                continue
            scanned_any = True
            spec = f"{remote_sha}..{local_sha}" if remote_sha != zero else f"{local_sha} --not --remotes"
            if remote_sha == zero:
                revs = _git(repo, "rev-list", local_sha, "--not", "--remotes")
                for sha in [x.strip() for x in revs.stdout.splitlines() if x.strip()]:
                    findings.extend(_scan_commit_range(repo, f"{sha}^!"))
            else:
                findings.extend(_scan_commit_range(repo, spec))
        if not scanned_any:
            upstream = _git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
            if upstream.returncode == 0 and upstream.stdout.strip():
                findings.extend(_scan_commit_range(repo, f"{upstream.stdout.strip()}..HEAD"))
        findings.extend(_scan_gitx_thoughts(repo))
        return findings

    if mode == "all":
        tracked = _git(repo, "ls-files")
        if tracked.returncode != 0:
            raise RuntimeError(tracked.stderr.strip() or "git ls-files failed")
        for rel in [x.strip() for x in tracked.stdout.splitlines() if x.strip()]:
            if why := forbidden_path_reason(rel):
                findings.append(Finding(rel, 0, "forbidden-file", why))
                continue
            f = repo / rel
            if not f.is_file():
                continue
            raw_bytes = f.read_bytes()
            if b"\x00" in raw_bytes[:4096]:
                continue
            findings.extend(scan_text(raw_bytes.decode("utf-8", errors="ignore"), rel))
        head_msg = _git(repo, "log", "-1", "--format=%B", "HEAD")
        if head_msg.returncode == 0 and head_msg.stdout.strip():
            findings.extend(scan_text(head_msg.stdout, "HEAD:commit-message"))
        findings.extend(_scan_gitx_thoughts(repo))
        return findings

    raise ValueError(f"unknown scan mode {mode!r}")


_PRE_COMMIT_SCRIPT = """#!/bin/sh
# Installed by `automatu install-hooks` (t-98063763ac): blocks secrets, personal
# contact info, private user paths, and real AU-XXXX-XXXX pass codes before commit.
set -e
REPO_ROOT="$(git rev-parse --show-toplevel)"
if [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
else
  PY="python"
fi
exec "$PY" -m automatu.cli check-secrets --repo "$REPO_ROOT" --staged
"""

_PRE_PUSH_SCRIPT = """#!/bin/sh
# Installed by `automatu install-hooks` (t-98063763ac): scans every unpushed
# commit blob, commit message, and .gitx thought before git push leaves this PC.
set -e
REPO_ROOT="$(git rev-parse --show-toplevel)"
if [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
else
  PY="python"
fi
exec "$PY" -m automatu.cli check-secrets --repo "$REPO_ROOT" --pre-push
"""


def install_hooks(repo_dir: str | Path = ".") -> list[str]:
    """Installs executable pre-commit and pre-push hooks in `<repo>/.git/hooks/`."""
    repo = Path(repo_dir).resolve()
    git_dir_proc = _git(repo, "rev-parse", "--git-dir")
    if git_dir_proc.returncode != 0:
        raise RuntimeError(f"not a git repository: {repo}")
    git_dir = Path(git_dir_proc.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = (repo / git_dir).resolve()
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    for name, content in (("pre-commit", _PRE_COMMIT_SCRIPT), ("pre-push", _PRE_PUSH_SCRIPT)):
        hp = hooks_dir / name
        hp.write_text(content, encoding="utf-8", newline="\n")
        if os.name != "nt":
            hp.chmod(hp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        written.append(str(hp))
    return written
