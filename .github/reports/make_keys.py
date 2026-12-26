"""Makes the two keys of /doctor report. AutomatU's maker runs this once:

    python .github/reports/make_keys.py

The key that opens reports goes straight into the secrets of the repository on
GitHub, by the gh program and its sign-in, and is neither shown nor kept: GitHub
gives it to the workflow and to nobody else. The key that locks them is public
and goes into automatu/report_key.txt, which is committed.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from automatu import report       # noqa: E402


def main(words: list[str]) -> int:
    file = ROOT / "automatu" / "report_key.txt"
    if file.exists() and "--again" not in words:
        print(f"There are keys already ({file}). With new ones, reports from every AutomatU that is out there can no longer be opened.\n"
              "If the opening key is lost or somebody has it, make new ones: add --again.")
        return 1
    gh = shutil.which("gh")
    if not gh:
        print("GitHub's own program, gh, is not on this PC: cli.github.com. Then: gh auth login, and this again.")
        return 1
    locks, opens = report.new_keys()
    done = subprocess.run([gh, "secret", "set", "REPORTS_KEY", "--repo", report.REPO], input=opens, text=True, encoding="utf-8")
    if done.returncode:
        print("GitHub did not take the key, so nothing was changed. What it said is above.")
        return 1
    file.write_text(locks + "\n", encoding="ascii")
    print(f"The opening key is among the secrets of {report.REPO}, as REPORTS_KEY.\nThe locking key is in {file}: commit it.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
