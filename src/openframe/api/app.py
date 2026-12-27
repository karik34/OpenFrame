"""FastAPI application wrapping OpenFrame's core engine for the Local Web Studio."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from openframe import __version__
from openframe.api.jobs import JobQueueManager, JobRecord, JobSubmission
from openframe.engine.pipeline import PipelineRunner
from openframe.project_io import ProjectWorkspace, init_project, slugify
from openframe.providers.comfyui import ComfyUIAdapterSpec
from openframe.providers.registry import ProviderRegistry
from openframe.renderers.ffmpeg import format_webvtt
from openframe.renderers.registry import RendererRegistry
from openframe.schemas.lockfile import Lockfile
from openframe.schemas.profiles import ProfilesConfig
from openframe.schemas.project import ProjectManifest, ResearchBrief, SceneSpec
from openframe.schemas.timeline import TimelineIR

_SCHEMA_MODELS = {
    "project_manifest": ProjectManifest,
    "profiles_config": ProfilesConfig,
    "scene_spec": SceneSpec,
    "research_brief": ResearchBrief,
    "timeline_ir": TimelineIR,
    "lockfile": Lockfile,
    "comfyui_adapter": ComfyUIAdapterSpec,
}


class CreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, description="Human-readable project title.")
    topic: str | None = Field(default=None, description="Optional research/script topic prompt.")
    empty_scenes: bool = Field(default=False, description="Skip starter scenes to generate from topic.")


class NarrativePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    markdown: str = Field(description="Master Markdown script contents (`script/narrative.md`).")


class SelectTakeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["image", "audio"]
    take_id: str = Field(min_length=1)
    profile: str | None = None


def _validate_safe_id(value: str, label: str = "id") -> str:
    if not value or "/" in value or "\\" in value or value in {".", ".."} or ".." in value:
        raise HTTPException(status_code=400, detail=f"Invalid {label}: '{value}'.")
    return value


class StudioWorkspaceManager:
    """Discovers and manages OpenFrame project directories under `workspace_root`."""

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _iter_project_dirs(self) -> list[tuple[str, Path]]:
        found: list[tuple[str, Path]] = []
        if (self.workspace_root / "openframe.yaml").is_file():
            found.append((self.workspace_root.name, self.workspace_root))
        for entry in sorted(self.workspace_root.iterdir()):
            if entry.is_dir() and (entry / "openframe.yaml").is_file():
                found.append((entry.name, entry))
        return found

    def list_projects(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for project_id, project_dir in self._iter_project_dirs():
            ws = ProjectWorkspace(project_dir)
            try:
                manifest = ws.load_manifest()
                scenes = ws.load_scenes()
            except Exception:
                continue
            video_file = ws.exports_dir / f"{manifest.slug}.mp4"
            items.append(
                {
                    "project_id": project_id,
                    "name": manifest.name,
                    "slug": manifest.slug,
                    "topic": manifest.topic,
                    "default_profile": manifest.default_profile,
                    "fps": manifest.fps,
                    "resolution": manifest.resolution.model_dump(mode="json"),
                    "scene_count": len(scenes),
                    "has_video": video_file.is_file(),
                }
            )
        return items

    def get_workspace(self, project_id: str) -> ProjectWorkspace:
        _validate_safe_id(project_id, "project_id")
        if project_id == self.workspace_root.name and (self.workspace_root / "openframe.yaml").is_file():
            return ProjectWorkspace(self.workspace_root)
        target = (self.workspace_root / project_id).resolve()
        if not target.is_relative_to(self.workspace_root):
            raise HTTPException(status_code=403, detail="Project path escapes workspace root.")
        if not (target / "openframe.yaml").is_file():
            raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
        return ProjectWorkspace(target)

    def create_project(self, req: CreateProjectRequest) -> tuple[str, ProjectWorkspace]:
        project_slug = slugify(req.title)
        target = (self.workspace_root / project_slug).resolve()
        if not target.is_relative_to(self.workspace_root):
            raise HTTPException(status_code=403, detail="Invalid project slug.")
        if (target / "openframe.yaml").is_file():
            raise HTTPException(
                status_code=409,
                detail=f"A project with id '{project_slug}' already exists.",
            )
        ws = init_project(
            target,
            title=req.title,
            topic=req.topic,
            empty_scenes=req.empty_scenes,
        )
        return project_slug, ws

    def build_project_snapshot(
        self,
        project_id: str,
        runner: PipelineRunner,
        profile: str | None = None,
    ) -> dict[str, Any]:
        ws = self.get_workspace(project_id)
        manifest = ws.load_manifest()
        profiles = ws.load_profiles()
        active_profile = profile or manifest.default_profile
        research = ws.load_research_brief()
        narrative = ws.narrative_path.read_text(encoding="utf-8") if ws.narrative_path.is_file() else ""
        scenes = ws.load_scenes()
        timeline = ws.load_timeline()
        lockfile = ws.load_lockfile(manifest.slug)

        try:
            dag_status = [
                {
                    "node_id": s.node_id,
                    "stage": s.stage,
                    "cached": s.cached,
                    "reason": s.reason,
                }
                for s in runner.inspect_status(ws, profile_name=active_profile)
            ]
        except Exception as exc:
            dag_status = [
                {
                    "node_id": "status",
                    "stage": "workspace",
                    "cached": False,
                    "reason": str(exc),
                }
            ]

        video_rel = f"exports/{manifest.slug}.mp4"
        srt_rel = f"exports/{manifest.slug}.srt"
        has_video = (ws.root / video_rel).is_file()
        has_srt = (ws.root / srt_rel).is_file()

        cache_tag = ""
        render_entry = lockfile.nodes.get("render")
        if render_entry and video_rel in render_entry.outputs:
            cache_tag = f"?sha={render_entry.outputs[video_rel][:8]}"
        elif render_entry:
            cache_tag = f"?sha={render_entry.cache_key[:8]}"

        return {
            "project_id": project_id,
            "manifest": manifest.model_dump(mode="json"),
            "profiles": profiles.model_dump(mode="json"),
            "active_profile": active_profile,
            "research": research.model_dump(mode="json") if research else None,
            "narrative": narrative,
            "scenes": [s.model_dump(mode="json") for s in scenes],
            "timeline": timeline.model_dump(mode="json") if timeline else None,
            "dag_status": dag_status,
            "exports": {
                "has_video": has_video,
                "video_url": f"/api/projects/{project_id}/files/{video_rel}{cache_tag}" if has_video else None,
                "captions_url": f"/api/projects/{project_id}/files/{srt_rel}{cache_tag}" if has_srt else None,
                "vtt_url": f"/api/projects/{project_id}/captions.vtt{cache_tag}",
            },
        }


def _default_studio_dist() -> Path | None:
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / "studio" / "dist"
    if (candidate / "index.html").is_file():
        return candidate
    return None


def create_app(workspace_root: Path, studio_dist: Path | None = None) -> FastAPI:
    """Create the OpenFrame Local Web Studio FastAPI application."""
    manager = StudioWorkspaceManager(workspace_root)
    runner = PipelineRunner()
    queue = JobQueueManager()
    resolved_dist = studio_dist if studio_dist is not None else _default_studio_dist()

    app = FastAPI(
        title="OpenFrame Studio API",
        version=__version__,
        description="Local API and SSE bridge for OpenFrame's reproducible video pipeline.",
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "workspace_root": str(manager.workspace_root),
        }

    @app.get("/api/schemas")
    def get_schemas() -> dict[str, Any]:
        return {name: model.model_json_schema() for name, model in _SCHEMA_MODELS.items()}

    @app.get("/api/adapters")
    def get_adapters() -> list[dict[str, str]]:
        preg = ProviderRegistry()
        rreg = RendererRegistry()
        return [
            {
                "name": desc.name,
                "capability": desc.capability,
                "description": desc.description,
            }
            for desc in (*preg.list_descriptors(), *rreg.list_descriptors())
        ]

    @app.get("/api/projects")
    def list_projects() -> list[dict[str, Any]]:
        return manager.list_projects()

    @app.post("/api/projects", status_code=201)
    def create_project(req: CreateProjectRequest) -> dict[str, Any]:
        project_id, _ = manager.create_project(req)
        return manager.build_project_snapshot(project_id, runner)

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str, profile: str | None = None) -> dict[str, Any]:
        return manager.build_project_snapshot(project_id, runner, profile=profile)

    @app.put("/api/projects/{project_id}/manifest")
    def update_manifest(project_id: str, manifest: ProjectManifest) -> dict[str, Any]:
        ws = manager.get_workspace(project_id)
        profiles = ws.load_profiles()
        if manifest.default_profile not in profiles.profiles:
            raise HTTPException(
                status_code=422,
                detail=f"default_profile '{manifest.default_profile}' is not defined in profiles.yaml.",
            )
        ws.save_manifest(manifest)
        return manager.build_project_snapshot(project_id, runner)

    @app.put("/api/projects/{project_id}/research")
    def update_research(project_id: str, brief: ResearchBrief) -> dict[str, Any]:
        ws = manager.get_workspace(project_id)
        ws.save_research_brief(brief)
        return manager.build_project_snapshot(project_id, runner)

    @app.put("/api/projects/{project_id}/narrative")
    def update_narrative(project_id: str, payload: NarrativePayload) -> dict[str, Any]:
        ws = manager.get_workspace(project_id)
        ws.save_narrative(payload.markdown)
        return manager.build_project_snapshot(project_id, runner)

    @app.post("/api/projects/{project_id}/scenes", status_code=201)
    def create_scene(project_id: str, scene: SceneSpec) -> dict[str, Any]:
        _validate_safe_id(scene.id, "scene.id")
        ws = manager.get_workspace(project_id)
        existing_ids = {s.id for s in ws.load_scenes()}
        if scene.id in existing_ids:
            raise HTTPException(status_code=409, detail=f"Scene '{scene.id}' already exists.")
        ws.save_scene(scene)
        return manager.build_project_snapshot(project_id, runner)

    @app.put("/api/projects/{project_id}/scenes/{scene_id}")
    def update_scene(project_id: str, scene_id: str, scene: SceneSpec) -> dict[str, Any]:
        _validate_safe_id(scene_id, "scene_id")
        _validate_safe_id(scene.id, "scene.id")
        ws = manager.get_workspace(project_id)
        scenes = ws.load_scenes()
        paths = ws.scene_files()
        target_path: Path | None = None
        for existing, path in zip(scenes, paths, strict=True):
            if existing.id == scene_id:
                target_path = path
                break
        if target_path is None:
            raise HTTPException(status_code=404, detail=f"Scene '{scene_id}' not found.")

        if scene.id != scene_id:
            if any(existing.id == scene.id for existing in scenes):
                raise HTTPException(status_code=409, detail=f"Scene '{scene.id}' already exists.")
            ws.save_scene(scene)
            target_path.unlink(missing_ok=True)
        else:
            ws.save_scene(scene, path=target_path)
        return manager.build_project_snapshot(project_id, runner)

    @app.delete("/api/projects/{project_id}/scenes/{scene_id}")
    def delete_scene(project_id: str, scene_id: str) -> dict[str, Any]:
        _validate_safe_id(scene_id, "scene_id")
        ws = manager.get_workspace(project_id)
        for existing, path in zip(ws.load_scenes(), ws.scene_files(), strict=True):
            if existing.id == scene_id:
                path.unlink()
                return manager.build_project_snapshot(project_id, runner)
        raise HTTPException(status_code=404, detail=f"Scene '{scene_id}' not found.")

    @app.post("/api/projects/{project_id}/scenes/{scene_id}/takes/select")
    def select_take(project_id: str, scene_id: str, req: SelectTakeRequest) -> dict[str, Any]:
        _validate_safe_id(scene_id, "scene_id")
        ws = manager.get_workspace(project_id)
        try:
            runner.select_scene_take(
                ws,
                scene_id=scene_id,
                kind=req.kind,
                take_id=req.take_id,
                profile_name=req.profile,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return manager.build_project_snapshot(project_id, runner, profile=req.profile)

    @app.get("/api/projects/{project_id}/files/{file_path:path}")
    def serve_project_file(project_id: str, file_path: str) -> FileResponse:
        ws = manager.get_workspace(project_id)
        resolved = (ws.root / file_path).resolve()
        if not resolved.is_relative_to(ws.root):
            raise HTTPException(status_code=403, detail="Access outside project directory is forbidden.")
        if not resolved.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {file_path}")
        return FileResponse(resolved)

    @app.get("/api/projects/{project_id}/captions.vtt")
    def serve_captions_vtt(project_id: str) -> Response:
        ws = manager.get_workspace(project_id)
        timeline = ws.load_timeline()
        vtt = format_webvtt(timeline.captions if timeline else [])
        return Response(content=vtt, media_type="text/vtt; charset=utf-8")

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, list[dict[str, Any]]]:
        return {"jobs": [j.model_dump(mode="json") for j in queue.list_jobs()]}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> JobRecord:
        job = queue.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        return job

    @app.post("/api/projects/{project_id}/jobs")
    def submit_job(
        project_id: str,
        req: JobSubmission,
        wait: bool = Query(default=False, description="Block until the submitted job finishes."),
    ) -> JobRecord:
        ws = manager.get_workspace(project_id)
        job = queue.submit(project_id, ws, req, runner)
        if wait:
            return queue.wait_for(job.id)
        return job

    @app.get("/api/events")
    async def stream_events(
        max_events: int | None = Query(
            default=None,
            ge=1,
            description="Optional cap on emitted SSE events before closing the stream.",
        ),
    ) -> StreamingResponse:
        loop = asyncio.get_running_loop()
        subscriber_q = queue.subscribe(loop)

        async def event_generator():
            emitted = 0
            try:
                initial = {
                    "event": "snapshot",
                    "jobs": [j.model_dump(mode="json") for j in queue.list_jobs()],
                }
                yield f"data: {json.dumps(initial)}\n\n"
                emitted += 1
                if max_events is not None and emitted >= max_events:
                    return
                while True:
                    try:
                        payload = await asyncio.wait_for(subscriber_q.get(), timeout=15.0)
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield f"data: {json.dumps(payload)}\n\n"
                    emitted += 1
                    if max_events is not None and emitted >= max_events:
                        return
            finally:
                queue.unsubscribe(subscriber_q)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    if resolved_dist is not None and (resolved_dist / "index.html").is_file():
        assets_dir = resolved_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="studio-assets")

        index_file = resolved_dist / "index.html"

        @app.get("/")
        def serve_studio_index() -> FileResponse:
            return FileResponse(index_file)

    return app
