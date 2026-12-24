"""Tests for the keyless GitHub Actions Demo CD and CI workflows (t-025b82d78f,
t-b653e9be9a, t-50716ff6ff)."""
from __future__ import annotations

from pathlib import Path


def test_demo_cd_workflow_uses_keyless_oidc_branch_lock_rollback_and_ci_range_scan():
    wf_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
    cd_demo = wf_dir / "cd-demo.yml"
    ci_yml = wf_dir / "ci.yml"
    assert cd_demo.is_file(), "cd-demo.yml must exist"
    assert not (wf_dir / "cd-prod.yml").exists(), "no untested placeholder prod workflow (t-b653e9be9a)"

    txt = cd_demo.read_text(encoding="utf-8")
    assert "environment: demo" in txt
    assert "github.ref == 'refs/heads/main'" in txt, "must block feature-branch manual deploys (t-50716ff6ff)"
    begun_by = txt.split("\non:\n", 1)[1].split("\npermissions:", 1)[0].split()
    assert begun_by == ["workflow_dispatch:"], "a push to main must leave the demo as it is"
    assert "workflow_run" not in txt
    assert txt.index("--workflow ci.yml") < txt.index("google-github-actions/auth@v2"), "untested code must stop before Google Cloud"
    assert "id-token: write" in txt
    assert "google-github-actions/auth@v2" in txt
    assert "workload_identity_provider:" in txt
    assert "github-cd-sa@automatu-cloud-paveen.iam.gserviceaccount.com" in txt
    assert "check-secrets --all" in txt
    assert "gcloud run services update-traffic automatu-web" in txt, "must roll back on failed smoke check"
    assert "failure()" in txt
    assert "--to-latest" in txt, "a deploy must undo a past rollback's pin, or it serves nothing"
    assert "latestReadyRevisionName" not in txt, "roll back to the revision serving, not the newest ready one"
    assert "credentials_json" not in txt, "must never use static service-account JSON keys"

    ci_txt = ci_yml.read_text(encoding="utf-8")
    assert "fetch-depth: 0" in ci_txt, "CI security-wall needs commit history for range scans"
    assert "check-secrets --range" in ci_txt, "CI must scan pushed/PR commit ranges, not only HEAD"
    assert 'check-secrets --range "${HEAD_SHA}"' in ci_txt, "with no previous tip, CI scans all history"

    from automatu.security_wall import scan_text
    assert scan_text(txt, ".github/workflows/cd-demo.yml") == []
    assert scan_text(ci_txt, ".github/workflows/ci.yml") == []
