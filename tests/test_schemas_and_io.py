"""Tests for OpenFrame schemas, project I/O, validation, and JSON Schema export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from openframe.cli import app
from openframe.project_io import ProjectWorkspace, init_project
from openframe.schemas.project import Resolution


def test_init_project_creates_expected_structure(tmp_path: Path) -> None:
    project_dir = tmp_path / "demo"
    ws = init_project(project_dir, title="My Open Video", topic="Open Source Film")

    assert ws.manifest_path.is_file()
    assert ws.profiles_path.is_file()
    assert ws.research_brief_path.is_file()
    assert ws.narrative_path.is_file()

    scenes = ws.load_scenes()
    assert len(scenes) == 3
    assert [s.id for s in scenes] == [
        "01-intro",
        "02-modular-workflow",
        "03-community-future",
    ]
    assert len({s.seed for s in scenes}) == 3

    profiles = ws.load_profiles()
    assert set(profiles.profiles) == {"local-mock", "local-self-hosted", "openai-compatible"}

    checks = ws.validate()
    assert any("Manifest OK" in line for line in checks)
    assert any("3 scene(s)" in line for line in checks)


def test_resolution_rejects_odd_and_non_positive_dimensions() -> None:
    with pytest.raises(ValidationError, match="even integers"):
        Resolution(width=1281, height=720)
    with pytest.raises(ValidationError, match="even integers"):
        Resolution(width=1280, height=719)
    with pytest.raises(ValidationError, match="positive integers"):
        Resolution(width=0, height=720)

    res = Resolution(width=640, height=360)
    assert res.width == 640
    assert res.height == 360


def test_schema_cli_exports_valid_json_schemas(tmp_path: Path) -> None:
    runner = CliRunner()
    out_dir = tmp_path / "schemas"
    result = runner.invoke(app, ["schema", "--out-dir", str(out_dir)])
    assert result.exit_code == 0, result.stdout

    expected = {
        "project_manifest.schema.json",
        "profiles_config.schema.json",
        "scene_spec.schema.json",
        "research_brief.schema.json",
        "timeline_ir.schema.json",
        "lockfile.schema.json",
        "comfyui_adapter.schema.json",
    }
    produced = {p.name for p in out_dir.glob("*.schema.json")}
    assert produced == expected

    for file_path in out_dir.glob("*.schema.json"):
        doc = json.loads(file_path.read_text(encoding="utf-8"))
        assert "properties" in doc
        assert "title" in doc


def test_workspace_validate_catches_missing_default_profile(tmp_path: Path) -> None:
    ws = init_project(tmp_path / "bad", title="Bad Profile Demo")
    manifest = ws.load_manifest()
    manifest.default_profile = "nonexistent-profile"
    ws.save_manifest(manifest)

    with pytest.raises(ValueError, match="nonexistent-profile"):
        ProjectWorkspace(ws.root).validate()
