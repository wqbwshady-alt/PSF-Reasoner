"""Public-demo workbench: path policy, shared token, and deploy instructions."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from psf_reasoner.api.access import (
    DEMO_CAVEAT,
    MAX_BODY_BYTES,
    WorkbenchConfigError,
    public_error_detail,
    redact_text,
)
from psf_reasoner.api.app import MAX_UPLOAD_BYTES, create_app
from psf_reasoner.api.fixtures import DEMO_FIXTURES
from psf_reasoner.api.serve import ensure_public_demo_config
from psf_reasoner.bootstrap import create_default_runner

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "test-demo-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _client(
    tmp_path: Path,
    *,
    access_token: str | None = None,
    mode: str | None = None,
    rate_limit_per_minute: int | None = 0,
    fixtures_dir: Path | None = None,
) -> TestClient:
    app = create_app(
        create_default_runner(),
        upload_dir=tmp_path / "uploads",
        access_token=access_token,
        mode=mode,
        rate_limit_per_minute=rate_limit_per_minute,
        fixtures_dir=fixtures_dir,
    )
    return TestClient(app)


def _forward_body(structure: dict) -> dict:
    return {
        "structure": structure,
        "ligand": {"identifier": "MK1"},
        "mutation": {"notation": "V82A", "chain": "A"},
    }


def test_public_mode_rejects_host_paths_without_echoing_them(
    structure_file: Path,
    tmp_path: Path,
) -> None:
    client = _client(tmp_path, mode="public", access_token="")
    host_path = str(structure_file.resolve())
    response = client.post("/forward", json=_forward_body({"path": host_path}))

    assert response.status_code == 400
    assert host_path not in response.text
    assert "fixture_id" in response.text
    assert "upload_id" in response.text


def test_public_mode_rejects_path_inside_the_upload_directory(
    structure_file: Path,
    tmp_path: Path,
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    planted = upload_dir / "planted.pdb"
    planted.write_bytes(structure_file.read_bytes())
    client = _client(tmp_path, mode="public", access_token="")

    response = client.post("/forward", json=_forward_body({"path": str(planted)}))

    assert response.status_code == 400
    assert str(planted) not in response.text


def test_public_mode_rejects_structure_path_query(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token="")
    host_path = str(ROOT / "examples" / "data" / "1sdt.cif")

    response = client.get("/structure", params={"path": host_path})

    assert response.status_code == 400
    assert host_path not in response.text
    assert "fixture_id" in response.text


def test_missing_token_is_401_and_health_stays_open(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["auth_required"] is True
    assert health.json()["mode"] == "public"

    blocked = client.get("/fixtures")
    assert blocked.status_code == 401
    assert blocked.json()["detail"] == "authentication required"
    assert TOKEN not in blocked.text

    page = client.get("/")
    assert page.status_code == 401
    assert "analysis-form" not in page.text
    assert DEMO_CAVEAT in page.text
    assert client.get("/client/app.js").status_code == 401


def test_wrong_token_is_403(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    response = client.get("/fixtures", headers={"Authorization": "Bearer not-the-token"})

    assert response.status_code == 403
    assert response.json()["detail"] == "invalid access token"
    assert TOKEN not in response.text


def test_query_string_token_is_ignored(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    response = client.get("/fixtures", params={"access_token": TOKEN})

    assert response.status_code == 401


def test_session_cookie_and_header_unlock_the_workbench(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)

    denied = client.get("/")
    assert denied.status_code == 401

    opened = client.post("/access/session", headers=AUTH)
    assert opened.status_code == 200
    assert TOKEN not in opened.text
    assert "psf_access_token" in opened.headers["set-cookie"]

    page = client.get("/")
    assert page.status_code == 200
    assert "analysis-form" in page.text
    assert DEMO_CAVEAT in page.text
    assert client.get("/client/app.js").status_code == 200

    header = {"X-PSF-Access-Token": TOKEN}
    assert client.get("/fixtures", headers=header).status_code == 200


def test_valid_token_analyzes_an_upload_without_leaking_the_directory(
    structure_file: Path,
    tmp_path: Path,
) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    with structure_file.open("rb") as handle:
        response = client.post(
            "/analyze-upload",
            headers=AUTH,
            data={
                "ligand": "MK1",
                "mutation": "V82A",
                "chain": "A",
                "phenotype": "drug_resistance",
            },
            files={"reference_file": ("reference.pdb", handle, "chemical/x-pdb")},
        )

    assert response.status_code == 200, response.text
    structure = response.json()["request"]["structure"]
    assert structure["upload_id"]
    assert structure["path"] == f"upload:{structure['upload_id']}"
    assert str(tmp_path) not in response.text
    assert "confidence" in response.json()
    assert response.json()["calibration_status"] == "heuristic"
    stored = client.get(f"/reports/{response.json()['report_id']}", headers=AUTH)
    assert stored.status_code == 200
    assert str(tmp_path) not in stored.text


def test_valid_token_serves_and_analyzes_a_bundled_fixture(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    fixture_path = (ROOT / "examples" / "data" / "1sdt.cif").resolve()

    served = client.get(
        "/structure",
        params={"fixture_id": "hiv1-protease-wt-1sdt"},
        headers=AUTH,
    )
    assert served.status_code == 200, served.text
    assert "ATOM" in served.text
    assert str(fixture_path) not in served.text

    analyzed = client.post(
        "/forward",
        headers={**AUTH, "Content-Type": "application/json"},
        json=_forward_body({"fixture_id": "hiv1-protease-wt-1sdt", "format": "mmcif"}),
    )
    assert analyzed.status_code == 200, analyzed.text
    structure = analyzed.json()["request"]["structure"]
    assert structure["fixture_id"] == "hiv1-protease-wt-1sdt"
    assert structure["path"] == "fixture:hiv1-protease-wt-1sdt"
    assert str(fixture_path) not in analyzed.text
    assert str(ROOT) not in analyzed.text


def test_explicit_local_mode_with_token_still_reads_host_paths(
    structure_file: Path,
    tmp_path: Path,
) -> None:
    client = _client(tmp_path, mode="local", access_token=TOKEN)
    denied = client.post("/forward", json=_forward_body({"path": str(structure_file)}))
    assert denied.status_code == 401

    allowed = client.post(
        "/forward",
        headers=AUTH,
        json=_forward_body({"path": str(structure_file)}),
    )
    assert allowed.status_code == 200, allowed.text


def test_configured_token_defaults_to_public_mode(
    structure_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSF_ACCESS_TOKEN", TOKEN)
    client = _client(tmp_path, rate_limit_per_minute=None)
    health = client.get("/health").json()
    assert health["mode"] == "public"
    assert health["auth_required"] is True
    assert health["rate_limit_per_minute"] == 60

    response = client.post(
        "/forward",
        headers=AUTH,
        json=_forward_body({"path": str(structure_file.resolve())}),
    )
    assert response.status_code == 400
    assert str(structure_file.resolve()) not in response.text


def test_rate_limit_applies_to_unauthenticated_calls(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN, rate_limit_per_minute=2)
    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/fixtures").status_code == 401
    assert client.get("/fixtures").status_code == 401
    blocked = client.get("/fixtures")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"
    assert "rate limit" in blocked.json()["detail"]


def test_upload_limit_stays_25_mb_and_errors_hide_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert MAX_UPLOAD_BYTES == 25 * 1024 * 1024
    monkeypatch.setattr("psf_reasoner.api.app.MAX_UPLOAD_BYTES", 32)
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    response = client.post(
        "/analyze-upload",
        headers=AUTH,
        data={"ligand": "MK1", "mutation": "V82A", "chain": "A", "phenotype": "drug_resistance"},
        files={"reference_file": ("big.pdb", b"ATOM" * 40, "chemical/x-pdb")},
    )
    assert response.status_code == 413
    assert str(tmp_path) not in response.text


def test_parse_failure_does_not_include_the_upload_path(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    response = client.post(
        "/analyze-upload",
        headers=AUTH,
        data={"ligand": "MK1", "mutation": "V82A", "chain": "A", "phenotype": "drug_resistance"},
        files={"reference_file": ("broken.cif", b"this is not mmCIF\n", "chemical/x-cif")},
    )
    assert response.status_code == 422
    assert str(tmp_path) not in response.text
    assert "/" not in response.json()["detail"] or "upload:" in response.json()["detail"]


def test_public_mode_disables_upload_maintenance(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="public", access_token=TOKEN)
    response = client.post("/admin/maintain-uploads", headers=AUTH)
    assert response.status_code == 403


def test_redact_text_replaces_known_server_paths(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    stored = upload_dir / "abc.pdb"
    stored.write_text("ATOM\n", encoding="ascii")
    fixture = tmp_path / "fixtures" / "1sdt.cif"
    fixture.parent.mkdir()
    fixture.write_text("data_\n", encoding="ascii")
    text = f"see {stored.resolve()} and {fixture.resolve()}"

    scrubbed = redact_text(text, upload_dir, {"hiv1-protease-wt-1sdt": fixture.resolve()})

    assert str(tmp_path) not in scrubbed
    assert "upload:abc.pdb" in scrubbed
    assert "fixture:hiv1-protease-wt-1sdt" in scrubbed


def test_public_error_detail_drops_unlisted_absolute_paths(tmp_path: Path) -> None:
    detail = public_error_detail("could not parse structure file /etc/passwd: bad", tmp_path, {})
    assert "/etc/passwd" not in detail
    assert "[path]" in detail


def test_require_flag_refuses_to_start_without_a_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PSF_REQUIRE_ACCESS_TOKEN", "1")
    monkeypatch.delenv("PSF_ACCESS_TOKEN", raising=False)
    with pytest.raises(WorkbenchConfigError, match="PSF_ACCESS_TOKEN"):
        create_app(create_default_runner(), upload_dir=tmp_path / "uploads", access_token="")


def test_entrypoint_refuses_missing_token_and_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PSF_ACCESS_TOKEN", raising=False)
    with pytest.raises(SystemExit) as missing:
        ensure_public_demo_config()
    assert missing.value.code == 1

    monkeypatch.setenv("PSF_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("PSF_WORKBENCH_MODE", "local")
    with pytest.raises(SystemExit) as local_mode:
        ensure_public_demo_config()
    assert local_mode.value.code == 1


def test_entrypoint_config_is_what_the_app_enforces(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSF_ACCESS_TOKEN", TOKEN)
    monkeypatch.delenv("PSF_WORKBENCH_MODE", raising=False)
    monkeypatch.delenv("PSF_REQUIRE_ACCESS_TOKEN", raising=False)
    ensure_public_demo_config()
    assert os.environ["PSF_WORKBENCH_MODE"] == "public"
    assert os.environ["PSF_REQUIRE_ACCESS_TOKEN"] == "1"

    client = _client(tmp_path)
    health = client.get("/health").json()
    assert health["mode"] == "public"
    assert health["auth_required"] is True
    assert client.get("/").status_code == 401


def test_container_and_docs_stay_consistent() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    docs = (ROOT / "docs" / "workbench-demo.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    serve = (ROOT / "src" / "psf_reasoner" / "api" / "serve.py").read_text(encoding="utf-8")
    page = (ROOT / "src" / "psf_reasoner" / "api" / "static" / "index.html").read_text(encoding="utf-8")
    client_js = (ROOT / "src" / "psf_reasoner" / "api" / "static" / "app.js").read_text(encoding="utf-8")
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "python:3.12" in dockerfile
    assert "PSF_REQUIRE_ACCESS_TOKEN=1" in dockerfile
    assert "PSF_WORKBENCH_MODE=public" in dockerfile
    assert "PSF_FIXTURES_DIR=/app/examples/data" in dockerfile
    assert "PSF_RATE_LIMIT_PER_MINUTE=60" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert 'ENTRYPOINT ["python", "-m", "psf_reasoner.api.serve"]' in dockerfile
    assert "USER appuser" in dockerfile
    assert "fpocket" not in dockerfile.lower()
    assert "cloud/Dockerfile" in dockerfile
    for spec in DEMO_FIXTURES:
        assert spec.filename in dockerfile
        assert spec.fixture_id in docs
        assert spec.fixture_id in client_js
    assert "examples/data/1sdt.cif" not in client_js

    assert DEMO_CAVEAT in dockerfile
    assert DEMO_CAVEAT in docs
    assert DEMO_CAVEAT in readme
    assert DEMO_CAVEAT in page

    assert "0.0.0.0" in serve
    assert 'os.environ.get("PORT", "8000")' in serve
    assert "0.0.0.0:8000" in docs
    assert "docker build -t psf-workbench ." in docs
    assert "-p 8000:8000" in docs
    assert "-e PSF_ACCESS_TOKEN=" in docs
    assert "Authorization: Bearer" in docs
    assert "X-PSF-Access-Token" in docs
    assert "25 MB" in docs
    assert "52 MB" in docs
    assert MAX_BODY_BYTES == 52 * 1024 * 1024
    assert "cloud/Dockerfile" in docs
    assert "not a binding-affinity predictor" in DEMO_CAVEAT
    assert "api/static/*" in project
    assert "Do not put a real token" in docs
