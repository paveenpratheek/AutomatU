"""Pre-commit, pre-push, and CI secret and privacy wall for Project AutomatU
(t-98063763ac, t-8b879ccd7f, t-32334b88e9, t-50716ff6ff).

Pure Python (standard library only, zero external binaries) so the exact same
rules run on Windows Git Bash, macOS, and Linux GitHub Actions without needing
Docker or Postgres. Kept in exact rule/hook parity with Project WorkDesk's
knowledgedesk/security_wall.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat
import subprocess
import sys

# Real AU-XXXX-XXXX demo pass codes (excludes placeholder AU-XXXX-XXXX and masked AU-XXXX-****).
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
# Matches +91 XXXXX XXXXX, 0XXXXXXXXXX, XXXXX XXXXX, XXXXX-XXXXX, and 10-digit Indian mobiles
# while ignoring t-9876543210 thought ids, decimals, and longer numeric ids (t-50716ff6ff).
_PHONE_RX = re.compile(r"(?<![\w.-])(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?![\w-])")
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
# Antigravity signs its commits with it. Only this one: anybody may have an address at google.com.
_SAFE_EMAILS = frozenset({"noreply@google.com"})
_SAFE_PHONES = frozenset({"9876543210", "0000000000"})
_SAFE_OS_USERS = frozenset({"me", "someone", "user", "example", "public", "default", "runner"})
_SAFE_DB_PASSWORDS = frozenset({"automatu", "postgres", "test", "password", "pass"})
_SAFE_BEARER_PREFIXES = ("your_", "test", "fake", "example", "dummy", "token_", "secret-mcp-tok")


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
    if _GCP_SA_RX.search(text) and '"private_key' in text:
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
            user = m.group(1).lower()
            domain = m.group(2).lower()
            # Exempt SSH git clone URLs like git@github.com:owner/repo.git (t-50716ff6ff).
            if user == "git" and m.end() < len(line) and line[m.end()] == ":":
                continue
            if f"{user}@{domain}" in _SAFE_EMAILS:
                continue
            if domain not in _SAFE_EMAIL_DOMAINS and not domain.endswith(".gserviceaccount.com"):
                out.append(Finding(where, idx, "personal-email", f"non-fixture email address (*@{domain})"))

        for m in _PHONE_RX.finditer(line):
            digits = re.sub(r"\D", "", m.group(0))
            if digits.startswith("91") and len(digits) == 12:
                digits = digits[2:]
            elif digits.startswith("0") and len(digits) == 11:
                digits = digits[1:]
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
    """Scans .gitx thought records so leaked PII or pass codes never hide in decision files."""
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


def _has_commit(repo: Path, sha: str) -> bool:
    return _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


REVIEWED_FILE = ".security-wall-reviewed"


def reviewed_history(repo: Path) -> set[tuple[str, str, str]]:
    """Findings in old commits the owner has reviewed and dealt with outside git
    (a leaked pass revoked, say), which only a history rewrite could remove.

    One per line in REVIEWED_FILE: `<full 40-char sha> <rule> <path>`, # for
    comments. Each exempts that one rule in that one file of that one commit:
    the same text in any other commit, file or rule is still refused, and a
    commit message or the files at HEAD are never exempt. A malformed line
    fails the scan rather than being ignored.
    """
    f = repo / REVIEWED_FILE
    out: set[tuple[str, str, str]] = set()
    if not f.is_file():
        return out
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split(None, 2)
        if len(parts) != 3 or not re.fullmatch(r"[0-9a-f]{40}", parts[0]):
            raise RuntimeError(f"{REVIEWED_FILE}: malformed line {raw!r} (want <full sha> <rule> <path>)")
        out.add((parts[0], parts[1], parts[2].replace("\\", "/")))
    return out


def _scan_commit_shas(repo: Path, shas: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    reviewed = reviewed_history(repo)
    for sha in shas:
        short = sha[:8]
        msg_proc = _git(repo, "log", "-1", "--format=%B", sha)
        if msg_proc.returncode != 0:
            raise RuntimeError(msg_proc.stderr.strip() or f"git log failed for {sha}")
        findings.extend(scan_text(msg_proc.stdout, f"commit:{short}:message"))
        changed = _git(repo, "diff-tree", "--root", "-r", "--no-commit-id", "--name-only", "--diff-filter=ACMR", sha)
        if changed.returncode != 0:
            raise RuntimeError(changed.stderr.strip() or f"git diff-tree failed for {sha}")
        for rel in [x.strip() for x in changed.stdout.splitlines() if x.strip()]:
            if why := forbidden_path_reason(rel):
                findings.append(Finding(f"commit:{short}:{rel}", 0, "forbidden-file", why))
                continue
            blob = _git(repo, "show", f"{sha}:{rel}")
            if blob.returncode == 0 and "\x00" not in blob.stdout[:4096]:
                findings.extend(f for f in scan_text(blob.stdout, f"commit:{short}:{rel}")
                                if (sha, f.rule, rel) not in reviewed)
    return findings


def _scan_commit_range(repo: Path, rev_spec: str) -> list[Finding]:
    """Scans every commit message AND every added/modified file blob across rev_spec.
    Fails closed (raises RuntimeError) if rev_spec cannot be resolved (t-50716ff6ff)."""
    revs = _git(repo, "rev-list", rev_spec)
    if revs.returncode != 0:
        raise RuntimeError(revs.stderr.strip() or f"git rev-list failed for {rev_spec!r}")
    return _scan_commit_shas(repo, [x.strip() for x in revs.stdout.splitlines() if x.strip()])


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
            if remote_sha != zero and _has_commit(repo, remote_sha):
                findings.extend(_scan_commit_range(repo, f"{remote_sha}..{local_sha}"))
            else:
                # New branch OR remote_sha missing locally (after rewrite / GitHub web edit):
                # fail closed by scanning every commit not reachable from any remote ref (t-50716ff6ff).
                revs = _git(repo, "rev-list", local_sha, "--not", "--remotes")
                if revs.returncode != 0:
                    raise RuntimeError(revs.stderr.strip() or f"git rev-list failed for {local_sha}")
                shas = [x.strip() for x in revs.stdout.splitlines() if x.strip()]
                if not shas and remote_sha != zero:
                    shas = [local_sha]
                findings.extend(_scan_commit_shas(repo, shas))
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


def _hook_script(flag: str, comment: str) -> str:
    py_fallback = Path(sys.executable).resolve().as_posix()
    return f"""#!/bin/sh
# {comment}
set -e
REPO_ROOT="$(git rev-parse --show-toplevel)"
if [ -x "$REPO_ROOT/.venv/Scripts/python.exe" ]; then
  PY="$REPO_ROOT/.venv/Scripts/python.exe"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
elif [ -x "{py_fallback}" ]; then
  PY="{py_fallback}"
else
  PY="python"
fi
exec "$PY" -m automatu.cli check-secrets --repo "$REPO_ROOT" {flag}
"""


def install_hooks(repo_dir: str | Path = ".") -> list[str]:
    """Installs local pre-commit and pre-push git hooks invoking `automatu check-secrets`."""
    repo = Path(repo_dir).resolve()
    git_dir_proc = _git(repo, "rev-parse", "--git-dir")
    if git_dir_proc.returncode != 0:
        raise RuntimeError(f"not a git repository: {repo}")
    git_dir = Path(git_dir_proc.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = (repo / git_dir).resolve()
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)

    pre_commit = _hook_script(
        "--staged",
        "Installed by automatu install-hooks (t-98063763ac): blocks secrets and PII before commit.",
    )
    pre_push = _hook_script(
        "--pre-push",
        "Installed by automatu install-hooks (t-98063763ac): scans unpushed commits before push.",
    )

    written: list[str] = []
    for name, content in (("pre-commit", pre_commit), ("pre-push", pre_push)):
        hp = hooks_dir / name
        hp.write_text(content, encoding="utf-8", newline="\n")
        if os.name != "nt":
            hp.chmod(hp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        written.append(str(hp))
    return written
