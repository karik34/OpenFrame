"""End-to-end DAG pipeline, caching invalidation, and FFmpeg rendering tests."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from openframe.engine.pipeline import PipelineRunner
from openframe.project_io import init_project
from openframe.schemas.project import Resolution


def _ffprobe(path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-show_entries",
            "stream=codec_type,codec_name,width,height",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(proc.stdout)


def test_pipeline_end_to_end_caching_and_partial_invalidation(tmp_path: Path) -> None:
    ws = init_project(tmp_path / "e2e", title="E2E Demo")
    manifest = ws.load_manifest()
    manifest.resolution = Resolution(width=320, height=180)
    manifest.fps = 12
    ws.save_manifest(manifest)

    runner = PipelineRunner()

    # Run 1: fresh build executes narration, visuals, timeline, and render.
    first = runner.run(ws, profile_name="local-mock", target_stage="render")
    assert ws.timeline_path.is_file()
    assert ws.lockfile_path.is_file()
    assert first.video_path is not None and first.video_path.is_file()
    assert first.captions_path is not None and first.captions_path.is_file()
    assert first.video_path.stat().st_size > 1000

    probe = _ffprobe(first.video_path)
    duration = float(probe["format"]["duration"])
    assert duration > 3.0
    video_streams = [s for s in probe["streams"] if s["codec_type"] == "video"]
    audio_streams = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    assert len(video_streams) == 1
    assert video_streams[0]["width"] == 320
    assert video_streams[0]["height"] == 180
    assert len(audio_streams) == 1

    # Status check immediately after build reports all nodes CLEAN.
    status_after_build = runner.inspect_status(ws, profile_name="local-mock")
    assert all(s.cached for s in status_after_build), status_after_build

    # Run 2: zero changes -> 100% cache hit.
    second = runner.run(ws, profile_name="local-mock", target_stage="render")
    assert len(second.rebuilt_nodes) == 0
    assert all(n.cached for n in second.nodes)

    # Edit ONLY scene 02's visual prompt.
    scenes = ws.load_scenes()
    scene2 = next(s for s in scenes if s.id == "02-modular-workflow")
    original_take = scene2.active_image_take
    scene2.visual_prompt = "Minimalist glass prism refracting teal light over dark studio desk"
    ws.save_scene(scene2)

    # Status should mark only visuals:02-modular-workflow, timeline, and render dirty.
    dirty_nodes = {s.node_id for s in runner.inspect_status(ws, profile_name="local-mock") if not s.cached}
    assert dirty_nodes == {"visuals:02-modular-workflow", "timeline", "render"}

    # Run 3: only visuals:02-modular-workflow, timeline, and render rebuild.
    third = runner.run(ws, profile_name="local-mock", target_stage="render")
    rebuilt_ids = {n.node_id for n in third.rebuilt_nodes}
    assert rebuilt_ids == {"visuals:02-modular-workflow", "timeline", "render"}

    # Confirm non-destructive take history retained the previous image take.
    reloaded_scene2 = next(s for s in ws.load_scenes() if s.id == "02-modular-workflow")
    assert len(reloaded_scene2.image_takes) == 2
    assert reloaded_scene2.active_image_take != original_take


def test_pipeline_generates_research_and_scenes_when_empty(tmp_path: Path) -> None:
    ws = init_project(
        tmp_path / "topic-only",
        title="Topic Video",
        topic="Community Cinema",
        empty_scenes=True,
    )
    assert ws.load_research_brief() is None
    assert ws.load_scenes() == []

    manifest = ws.load_manifest()
    manifest.resolution = Resolution(width=320, height=180)
    manifest.fps = 12
    ws.save_manifest(manifest)

    runner = PipelineRunner()
    summary = runner.run(ws, profile_name="local-mock", target_stage="render")

    assert ws.load_research_brief() is not None
    assert len(ws.load_scenes()) == 3
    assert summary.video_path is not None and summary.video_path.is_file()
    assert summary.captions_path is not None and summary.captions_path.is_file()

    # Subsequent status must be completely clean.
    assert all(s.cached for s in runner.inspect_status(ws, profile_name="local-mock"))
