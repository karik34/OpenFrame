"""Integration tests for the OpenFrame FastAPI Studio server, SSE queue, and multi-take API."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from openframe import __version__
from openframe.api import create_app


def _create_small_project(client: TestClient, title: str = "Studio API Demo") -> dict:
    resp = client.post("/api/projects", json={"title": title, "topic": "Open Video Studio"})
    assert resp.status_code == 201, resp.text
    snap = resp.json()
    manifest = snap["manifest"]
    manifest["resolution"] = {"width": 320, "height": 180}
    manifest["fps"] = 12
    upd = client.put(f"/api/projects/{snap['project_id']}/manifest", json=manifest)
    assert upd.status_code == 200, upd.text
    return upd.json()


def test_health_schemas_adapters_and_static_serving(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><title>OpenFrame Studio Test</title>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok')", encoding="utf-8")

    app = create_app(tmp_path / "workspace", studio_dist=dist_dir)
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["version"] == __version__

    schemas = client.get("/api/schemas")
    assert schemas.status_code == 200
    assert "scene_spec" in schemas.json()
    assert "timeline_ir" in schemas.json()

    adapters = client.get("/api/adapters")
    assert adapters.status_code == 200
    names = {item["name"] for item in adapters.json()}
    assert {"mock-text", "tone-speech", "procedural-image", "comfyui-image", "ffmpeg"}.issubset(names)

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "OpenFrame Studio Test" in index_resp.text


def test_project_crud_validation_and_sse_snapshot(tmp_path: Path) -> None:
    app = create_app(tmp_path / "workspace")
    client = TestClient(app)

    snap = _create_small_project(client, title="CRUD Demo")
    pid = snap["project_id"]

    # Duplicate project returns 409.
    dup = client.post("/api/projects", json={"title": "CRUD Demo"})
    assert dup.status_code == 409

    # Project listing includes created project.
    listed = client.get("/api/projects")
    assert listed.status_code == 200
    assert any(item["project_id"] == pid for item in listed.json())

    # Odd resolution rejected with 422.
    bad_manifest = dict(snap["manifest"])
    bad_manifest["resolution"] = {"width": 321, "height": 180}
    assert client.put(f"/api/projects/{pid}/manifest", json=bad_manifest).status_code == 422

    # Research & narrative updates persist.
    brief = {
        "topic": "Modular Film",
        "summary": "Updated summary text.",
        "key_points": ["Point A", "Point B"],
        "sources": ["https://example.org"],
    }
    r_resp = client.put(f"/api/projects/{pid}/research", json=brief)
    assert r_resp.status_code == 200
    assert r_resp.json()["research"]["summary"] == "Updated summary text."

    n_resp = client.put(f"/api/projects/{pid}/narrative", json={"markdown": "# Updated Narrative\n"})
    assert n_resp.status_code == 200
    assert n_resp.json()["narrative"] == "# Updated Narrative\n"

    # Scene create, update, and delete.
    new_scene = {
        "id": "04-epilogue",
        "title": "Epilogue",
        "narration": "Closing remarks.",
        "visual_prompt": "Calm dusk skyline",
        "seed": 404,
        "motion": "static",
        "transition": "cut",
        "padding_sec": 0.2,
    }
    c_resp = client.post(f"/api/projects/{pid}/scenes", json=new_scene)
    assert c_resp.status_code == 201
    assert any(s["id"] == "04-epilogue" for s in c_resp.json()["scenes"])

    new_scene["title"] = "Epilogue Revised"
    u_resp = client.put(f"/api/projects/{pid}/scenes/04-epilogue", json=new_scene)
    assert u_resp.status_code == 200
    assert next(s for s in u_resp.json()["scenes"] if s["id"] == "04-epilogue")["title"] == "Epilogue Revised"

    d_resp = client.delete(f"/api/projects/{pid}/scenes/04-epilogue")
    assert d_resp.status_code == 200
    assert not any(s["id"] == "04-epilogue" for s in d_resp.json()["scenes"])

    # SSE endpoint emits initial snapshot frame and terminates cleanly with max_events=1.
    sse = client.get("/api/events?max_events=1")
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    data_lines = [line for line in sse.text.splitlines() if line.startswith("data: ")]
    assert len(data_lines) == 1
    payload = json.loads(data_lines[0][len("data: ") :])
    assert payload["event"] == "snapshot"
    assert isinstance(payload["jobs"], list)


def test_build_file_serving_vtt_and_multitake_switching(tmp_path: Path) -> None:
    workspace_dir = tmp_path / "workspace"
    app = create_app(workspace_dir)
    client = TestClient(app)

    snap = _create_small_project(client, title="Render Take Demo")
    pid = snap["project_id"]

    # Build full video via job queue (?wait=true).
    job_resp = client.post(
        f"/api/projects/{pid}/jobs?wait=true",
        json={"kind": "build", "stage": "render"},
    )
    assert job_resp.status_code == 200, job_resp.text
    job = job_resp.json()
    assert job["status"] == "completed", job
    assert job["progress_pct"] == 100
    assert job["result"]["has_video"] is True

    after_build = client.get(f"/api/projects/{pid}").json()
    assert after_build["exports"]["has_video"] is True
    video_url = after_build["exports"]["video_url"]
    assert video_url is not None

    # Video bytes served cleanly.
    video_resp = client.get(video_url)
    assert video_resp.status_code == 200
    assert len(video_resp.content) > 1000

    # Path traversal blocked (normalized or explicit encoded dot-dots).
    trav_resp = client.get(f"/api/projects/{pid}/files/..%2F..%2Fpyproject.toml")
    assert trav_resp.status_code in {403, 404}

    # WebVTT captions served cleanly.
    vtt_resp = client.get(f"/api/projects/{pid}/captions.vtt")
    assert vtt_resp.status_code == 200
    assert "text/vtt" in vtt_resp.headers["content-type"]
    assert vtt_resp.text.startswith("WEBVTT")

    # Capture scene 01-intro original take before generating an alternate take.
    scene1_before = next(s for s in after_build["scenes"] if s["id"] == "01-intro")
    orig_take_id = scene1_before["active_image_take"]
    orig_take_path = next(
        t["asset_path"] for t in scene1_before["image_takes"] if t["take_id"] == orig_take_id
    )

    # Generate alternate image take with seed=909.
    take_job = client.post(
        f"/api/projects/{pid}/jobs?wait=true",
        json={"kind": "take_image", "scene_id": "01-intro", "seed": 909},
    )
    assert take_job.status_code == 200, take_job.text
    assert take_job.json()["status"] == "completed", take_job.json()

    after_take = client.get(f"/api/projects/{pid}").json()
    scene1_mid = next(s for s in after_take["scenes"] if s["id"] == "01-intro")
    assert len(scene1_mid["image_takes"]) == 2
    assert scene1_mid["active_image_take"] != orig_take_id
    assert scene1_mid["seed"] == 909
    dag_mid = {item["node_id"]: item["cached"] for item in after_take["dag_status"]}
    assert dag_mid["visuals:01-intro"] is True
    assert dag_mid["render"] is False

    # Switch back to original first take.
    sel_resp = client.post(
        f"/api/projects/{pid}/scenes/01-intro/takes/select",
        json={"kind": "image", "take_id": orig_take_id},
    )
    assert sel_resp.status_code == 200, sel_resp.text
    after_select = sel_resp.json()
    scene1_after = next(s for s in after_select["scenes"] if s["id"] == "01-intro")
    assert scene1_after["active_image_take"] == orig_take_id
    assert scene1_after["seed"] == 101
    assert after_select["timeline"]["video_track"][0]["asset_path"] == orig_take_path

    # Content-addressed cache recognizes the restored Take 1 timeline matches the rendered MP4.
    dag_map = {item["node_id"]: item["cached"] for item in after_select["dag_status"]}
    assert dag_map["visuals:01-intro"] is True
    assert dag_map["render"] is True

    # Confirm second audio take preserves both audio files on disk.
    aud_job = client.post(
        f"/api/projects/{pid}/jobs?wait=true",
        json={"kind": "take_audio", "scene_id": "01-intro"},
    )
    assert aud_job.status_code == 200
    assert aud_job.json()["status"] == "completed"
    after_aud = client.get(f"/api/projects/{pid}").json()
    scene1_aud = next(s for s in after_aud["scenes"] if s["id"] == "01-intro")
    assert len(scene1_aud["audio_takes"]) == 2
