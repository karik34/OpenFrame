"""Thread-safe background job queue with live asyncio SSE event broadcasting."""

from __future__ import annotations

import asyncio
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from openframe.engine.pipeline import PipelineRunner
from openframe.project_io import ProjectWorkspace


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class JobKind(StrEnum):
    """Supported background pipeline actions triggered from the Web Studio."""

    BUILD = "build"
    RENDER = "render"
    TAKE_IMAGE = "take_image"
    TAKE_AUDIO = "take_audio"


class JobSubmission(BaseModel):
    """Request payload for submitting a build, render, or single-scene take job."""

    model_config = ConfigDict(extra="forbid")

    kind: JobKind = Field(default=JobKind.BUILD, description="Job operation kind.")
    profile: str | None = Field(default=None, description="Optional execution profile override.")
    stage: str = Field(default="render", description="Target DAG stage for build jobs.")
    force: bool = Field(default=False, description="Force rebuild ignoring cache.")
    regenerate_script: bool = Field(default=False, description="Regenerate research and scenes from topic.")
    scene_id: str | None = Field(default=None, description="Scene slug required for take_image/take_audio jobs.")
    seed: int | None = Field(default=None, ge=0, description="Optional seed override for take_image jobs.")
    voice: str | None = Field(default=None, description="Optional voice override for take_audio jobs.")


class JobEvent(BaseModel):
    """Single progress log entry recorded on a JobRecord."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    type: str
    message: str
    node_id: str | None = None
    cached: bool | None = None
    progress_pct: int | None = None


class JobRecord(BaseModel):
    """Serializable state and event log for a queued, running, or completed job."""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    kind: JobKind
    status: Literal["queued", "running", "completed", "failed"]
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    progress_pct: int = 0
    error: str | None = None
    events: list[JobEvent] = Field(default_factory=list)
    result: dict[str, Any] = Field(default_factory=dict)


class JobQueueManager:
    """Serializes workspace pipeline/render jobs and broadcasts SSE updates."""

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="openframe-job")
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._done_events: dict[str, threading.Event] = {}
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []

    def list_jobs(self) -> list[JobRecord]:
        with self._lock:
            return [job.model_copy(deep=True) for job in reversed(self._jobs.values())]

    def get_job(self, job_id: str) -> JobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job is not None else None

    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        with self._lock:
            self._subscribers.append((loop, queue))
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers = [(lp, q) for lp, q in self._subscribers if q is not queue]

    def _broadcast(self, payload: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for loop, queue in subs:
            if loop.is_closed():
                continue

            def _push(target_q: asyncio.Queue[dict[str, Any]] = queue, data: dict[str, Any] = payload) -> None:
                if target_q.full():
                    try:
                        target_q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    target_q.put_nowait(data)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_push)
            except RuntimeError:
                pass

    def _update_job(
        self,
        job_id: str,
        *,
        status: Literal["queued", "running", "completed", "failed"] | None = None,
        progress_pct: int | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        error: str | None = None,
        event: JobEvent | None = None,
        result: dict[str, Any] | None = None,
    ) -> JobRecord:
        with self._lock:
            job = self._jobs[job_id]
            if status is not None:
                job.status = status
            if progress_pct is not None:
                job.progress_pct = max(0, min(100, progress_pct))
            if started_at is not None:
                job.started_at = started_at
            if finished_at is not None:
                job.finished_at = finished_at
            if error is not None:
                job.error = error
            if event is not None:
                job.events.append(event)
            if result is not None:
                job.result = result
            snapshot = job.model_copy(deep=True)
        self._broadcast({"event": "job_updated", "job": snapshot.model_dump(mode="json")})
        return snapshot

    def submit(
        self,
        project_id: str,
        workspace: ProjectWorkspace,
        req: JobSubmission,
        runner: PipelineRunner,
    ) -> JobRecord:
        job_id = uuid.uuid4().hex[:10]
        now = _utc_now_iso()
        job = JobRecord(
            id=job_id,
            project_id=project_id,
            kind=req.kind,
            status="queued",
            created_at=now,
            events=[
                JobEvent(
                    timestamp=now,
                    type="queued",
                    message=f"Queued {req.kind.value} job for '{project_id}'.",
                    progress_pct=0,
                )
            ],
        )
        done_event = threading.Event()
        with self._lock:
            self._jobs[job_id] = job
            self._done_events[job_id] = done_event
            initial_snapshot = job.model_copy(deep=True)

        self._broadcast({"event": "job_updated", "job": initial_snapshot.model_dump(mode="json")})
        self._executor.submit(self._run_job, job_id, workspace, req, runner, done_event)
        return initial_snapshot

    def wait_for(self, job_id: str, timeout: float = 120.0) -> JobRecord:
        with self._lock:
            ev = self._done_events.get(job_id)
        if ev is not None:
            ev.wait(timeout=timeout)
        job = self.get_job(job_id)
        if job is None:
            raise KeyError(f"Unknown job id '{job_id}'.")
        return job

    def _run_job(
        self,
        job_id: str,
        workspace: ProjectWorkspace,
        req: JobSubmission,
        runner: PipelineRunner,
        done_event: threading.Event,
    ) -> None:
        self._update_job(
            job_id,
            status="running",
            started_at=_utc_now_iso(),
            event=JobEvent(
                timestamp=_utc_now_iso(),
                type="started",
                message=f"Running {req.kind.value} job...",
                progress_pct=2,
            ),
            progress_pct=2,
        )

        def on_event(raw: dict[str, Any]) -> None:
            ev_type = str(raw.get("type", "info"))
            node_id = raw.get("node_id")
            if ev_type == "node_started":
                self._update_job(
                    job_id,
                    event=JobEvent(
                        timestamp=_utc_now_iso(),
                        type=ev_type,
                        node_id=node_id,
                        message=f"Starting {node_id}",
                    ),
                )
            elif ev_type == "node_finished":
                done_count = int(raw.get("completed", 0))
                total_count = max(1, int(raw.get("total", 1)))
                pct = min(99, int(round((done_count / total_count) * 100)))
                cached = bool(raw.get("cached", False))
                reason = str(raw.get("reason", ""))
                action = "Cached" if cached else "Built"
                self._update_job(
                    job_id,
                    progress_pct=pct,
                    event=JobEvent(
                        timestamp=_utc_now_iso(),
                        type=ev_type,
                        node_id=node_id,
                        cached=cached,
                        progress_pct=pct,
                        message=f"{action} {node_id} ({reason})",
                    ),
                )

        try:
            result_data: dict[str, Any]
            if req.kind in {JobKind.BUILD, JobKind.RENDER}:
                target_stage = "render" if req.kind == JobKind.RENDER else req.stage
                summary = runner.run(
                    workspace,
                    profile_name=req.profile,
                    target_stage=target_stage,
                    force=req.force,
                    regenerate_script=req.regenerate_script,
                    on_event=on_event,
                )
                result_data = {
                    "profile_name": summary.profile_name,
                    "target_stage": summary.target_stage,
                    "rebuilt_count": len(summary.rebuilt_nodes),
                    "cached_count": len(summary.cached_nodes),
                    "has_video": bool(summary.video_path and summary.video_path.is_file()),
                }
            elif req.kind == JobKind.TAKE_IMAGE:
                if not req.scene_id:
                    raise ValueError("scene_id is required for take_image jobs.")
                updated_scene = runner.generate_scene_take(
                    workspace,
                    scene_id=req.scene_id,
                    kind="image",
                    profile_name=req.profile,
                    seed=req.seed,
                    on_event=on_event,
                )
                result_data = {
                    "scene_id": updated_scene.id,
                    "kind": "image",
                    "active_take": updated_scene.active_image_take,
                    "take_count": len(updated_scene.image_takes),
                }
            elif req.kind == JobKind.TAKE_AUDIO:
                if not req.scene_id:
                    raise ValueError("scene_id is required for take_audio jobs.")
                updated_scene = runner.generate_scene_take(
                    workspace,
                    scene_id=req.scene_id,
                    kind="audio",
                    profile_name=req.profile,
                    voice=req.voice,
                    on_event=on_event,
                )
                result_data = {
                    "scene_id": updated_scene.id,
                    "kind": "audio",
                    "active_take": updated_scene.active_audio_take,
                    "take_count": len(updated_scene.audio_takes),
                }
            else:
                raise ValueError(f"Unsupported job kind: {req.kind}")

            self._update_job(
                job_id,
                status="completed",
                progress_pct=100,
                finished_at=_utc_now_iso(),
                result=result_data,
                event=JobEvent(
                    timestamp=_utc_now_iso(),
                    type="completed",
                    message=f"Completed {req.kind.value} job.",
                    progress_pct=100,
                ),
            )
        except Exception as exc:
            self._update_job(
                job_id,
                status="failed",
                finished_at=_utc_now_iso(),
                error=str(exc),
                event=JobEvent(
                    timestamp=_utc_now_iso(),
                    type="failed",
                    message=f"Failed: {exc}",
                ),
            )
        finally:
            done_event.set()
