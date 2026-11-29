"""Tests for the keyless GitHub Actions Demo CD workflow (t-025b82d78f,
t-b653e9be9a)."""
from __future__ import annotations

from pathlib import Path


def test_demo_cd_workflow_uses_keyless_oidc_and_has_no_placeholder_prod_workflow():
    wf_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
    cd_demo = wf_dir / "cd-demo.yml"
    assert cd_demo.is_file(), "cd-demo.yml must exist"
    assert not (wf_dir / "cd-prod.yml").exists(), "no untested placeholder prod workflow (t-b653e9be9a)"

    txt = cd_demo.read_text(encoding="utf-8")
    assert "environment: demo" in txt
    assert "id-token: write" in txt
    assert "google-github-actions/auth@v2" in txt
    assert "workload_identity_provider:" in txt
    assert "github-cd-sa@automatu-cloud-paveen.iam.gserviceaccount.com" in txt
    assert "check-secrets --all" in txt
    assert "credentials_json" not in txt, "must never use static service-account JSON keys"

    from automatu.security_wall import scan_text
    assert scan_text(txt, ".github/workflows/cd-demo.yml") == []
