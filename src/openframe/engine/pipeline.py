"""Deterministic DAG pipeline runner with content-addressed caching and provenance locking."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from openframe.engine.timeline_builder import build_timeline
from openframe.hashing import sha256_data, sha256_file
from openframe.project_io import ProjectWorkspace
from openframe.providers.base import ImageRequest
from openframe.providers.mock import probe_audio_duration
from openframe.providers.registry import ProviderRegistry
from openframe.renderers.registry import RendererRegistry
from openframe.schemas.lockfile import Lockfile, NodeLockEntry
from openframe.schemas.profiles import ExecutionProfile
from openframe.schemas.project import ProjectManifest, SceneSpec, TakeRecord
from openframe.schemas.timeline import TimelineIR, WordTiming

STAGES: tuple[str, ...] = ("research", "script", "narration", "visuals", "timeline", "render")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class NodeStatus:
    """Cache diagnostic for a single DAG node."""

    node_id: str
    stage: str
    cached: bool
    reason: str


@dataclass
class PipelineRunSummary:
    """Execution summary returned by `PipelineRunner.run()`."""

    profile_name: str
    target_stage: str
    nodes: list[NodeStatus] = field(default_factory=list)
    timeline_path: Path | None = None
    video_path: Path | None = None
    captions_path: Path | None = None

    @property
    def rebuilt_nodes(self) -> list[NodeStatus]:
        return [n for n in self.nodes if not n.cached]

    @property
    def cached_nodes(self) -> list[NodeStatus]:
        return [n for n in self.nodes if n.cached]


class PipelineRunner:
    """Runs and inspects OpenFrame's reproducible 6-stage video production DAG."""

    def __init__(
        self,
        provider_registry: ProviderRegistry | None = None,
        renderer_registry: RendererRegistry | None = None,
    ) -> None:
        self.providers = provider_registry or ProviderRegistry()
        self.renderers = renderer_registry or RendererRegistry()

    def _check_entry(
        self,
        workspace: ProjectWorkspace,
        lockfile: Lockfile,
        node_id: str,
        expected_key: str,
    ) -> tuple[bool, str]:
        entry = lockfile.nodes.get(node_id)
        if entry is None:
            return False, "no lock entry"
        if entry.cache_key != expected_key:
            return False, "input or config changed"
        for rel_path, expected_sha in entry.outputs.items():
            target = workspace.root / rel_path
            if not target.is_file():
                return False, f"output file missing: {rel_path}"
            if sha256_file(target) != expected_sha:
                return False, f"output file modified: {rel_path}"
        return True, "cached"

    def _research_cache_key(self, workspace: ProjectWorkspace) -> str | None:
        if not workspace.research_brief_path.is_file():
            return None
        return sha256_data(
            {
                "stage": "research",
                "brief_sha256": sha256_file(workspace.research_brief_path),
            }
        )

    def _script_cache_key(self, scenes: list[SceneSpec]) -> str | None:
        if not scenes:
            return None
        return sha256_data(
            {
                "stage": "script",
                "scene_ids": [s.id for s in scenes],
            }
        )

    def _narration_cache_key(
        self,
        manifest: ProjectManifest,
        scene: SceneSpec,
        speech_fp: dict[str, Any],
        align_fp: dict[str, Any],
    ) -> str:
        effective_voice = scene.voice or manifest.style.voice
        return sha256_data(
            {
                "stage": "narration",
                "scene_id": scene.id,
                "narration": scene.narration,
                "voice": effective_voice,
                "speech": speech_fp,
                "alignment": align_fp,
            }
        )

    def _visuals_cache_key(
        self,
        manifest: ProjectManifest,
        scene: SceneSpec,
        image_fp: dict[str, Any],
    ) -> str:
        effective_neg = (
            scene.negative_prompt if scene.negative_prompt is not None else manifest.style.negative_prompt
        )
        return sha256_data(
            {
                "stage": "visuals",
                "scene_id": scene.id,
                "visual_prompt": scene.visual_prompt,
                "negative_prompt": effective_neg,
                "seed": scene.seed,
                "resolution": manifest.resolution,
                "visual_style": manifest.style.visual_style,
                "image": image_fp,
            }
        )

    def _timeline_cache_key(
        self,
        manifest: ProjectManifest,
        scenes: list[SceneSpec],
        audio_durations: dict[str, float],
        alignment_hashes: dict[str, str],
    ) -> str:
        scene_payload = []
        for scene in scenes:
            audio_take = scene.get_active_audio_take()
            image_take = scene.get_active_image_take()
            scene_payload.append(
                {
                    "id": scene.id,
                    "audio_sha256": audio_take.sha256 if audio_take else None,
                    "audio_duration_sec": audio_durations.get(scene.id),
                    "alignment_sha256": alignment_hashes.get(scene.id),
                    "image_sha256": image_take.sha256 if image_take else None,
                    "motion": scene.motion,
                    "transition": scene.transition,
                    "padding_sec": scene.padding_sec,
                }
            )
        return sha256_data(
            {
                "stage": "timeline",
                "project_slug": manifest.slug,
                "fps": manifest.fps,
                "resolution": manifest.resolution,
                "burn_captions": manifest.style.burn_captions,
                "scenes": scene_payload,
            }
        )

    def _render_cache_key(self, timeline_sha256: str, renderer_fp: dict[str, Any]) -> str:
        return sha256_data(
            {
                "stage": "render",
                "timeline_sha256": timeline_sha256,
                "renderer": renderer_fp,
            }
        )

    def _alignment_path_for_audio(self, audio_path: Path) -> Path:
        return audio_path.with_suffix(".align.json")

    def inspect_status(
        self,
        workspace: ProjectWorkspace,
        profile_name: str | None = None,
    ) -> list[NodeStatus]:
        """Inspect every node in the DAG and report whether it is cached (CLEAN) or DIRTY."""
        manifest = workspace.load_manifest()
        _, profile = workspace.resolve_profile(profile_name)
        lockfile = workspace.load_lockfile(manifest.slug)
        scenes = workspace.load_scenes()

        speech_provider = self.providers.create_speech(profile.speech, workspace.root)
        align_provider = self.providers.create_alignment(profile.alignment, workspace.root)
        image_provider = self.providers.create_image(profile.image, workspace.root)
        renderer = self.renderers.create(profile.renderer)

        speech_fp = speech_provider.config_fingerprint()
        align_fp = align_provider.config_fingerprint()
        image_fp = image_provider.config_fingerprint()
        renderer_fp = renderer.config_fingerprint()

        statuses: list[NodeStatus] = []

        # Research
        r_key = self._research_cache_key(workspace)
        if r_key is None:
            statuses.append(NodeStatus("research", "research", False, "research brief missing"))
        else:
            ok, reason = self._check_entry(workspace, lockfile, "research", r_key)
            statuses.append(NodeStatus("research", "research", ok, reason))

        # Script
        s_key = self._script_cache_key(scenes)
        if s_key is None:
            statuses.append(NodeStatus("script", "script", False, "no scenes defined"))
        else:
            ok, reason = self._check_entry(workspace, lockfile, "script", s_key)
            statuses.append(NodeStatus("script", "script", ok, reason))

        # Narration & Visuals
        media_dirty = False
        audio_durations: dict[str, float] = {}
        alignment_hashes: dict[str, str] = {}
        for scene in scenes:
            n_key = self._narration_cache_key(manifest, scene, speech_fp, align_fp)
            ok, reason = self._check_entry(workspace, lockfile, f"narration:{scene.id}", n_key)
            if not ok:
                media_dirty = True
            else:
                entry = lockfile.nodes[f"narration:{scene.id}"]
                audio_durations[scene.id] = float(entry.metadata.get("duration_sec", 0.0))
                for rel_path, sha in entry.outputs.items():
                    if rel_path.endswith(".align.json"):
                        alignment_hashes[scene.id] = sha
            statuses.append(NodeStatus(f"narration:{scene.id}", "narration", ok, reason))

        for scene in scenes:
            v_key = self._visuals_cache_key(manifest, scene, image_fp)
            ok, reason = self._check_entry(workspace, lockfile, f"visuals:{scene.id}", v_key)
            if not ok:
                media_dirty = True
            statuses.append(NodeStatus(f"visuals:{scene.id}", "visuals", ok, reason))

        # Timeline
        if not scenes:
            statuses.append(NodeStatus("timeline", "timeline", False, "no scenes defined"))
            statuses.append(NodeStatus("render", "render", False, "upstream node dirty"))
            return statuses

        if media_dirty:
            statuses.append(NodeStatus("timeline", "timeline", False, "upstream node dirty"))
            statuses.append(NodeStatus("render", "render", False, "upstream node dirty"))
            return statuses

        t_key = self._timeline_cache_key(manifest, scenes, audio_durations, alignment_hashes)
        t_ok, t_reason = self._check_entry(workspace, lockfile, "timeline", t_key)
        statuses.append(NodeStatus("timeline", "timeline", t_ok, t_reason))

        if not t_ok or not workspace.timeline_path.is_file():
            statuses.append(NodeStatus("render", "render", False, "upstream node dirty"))
        else:
            render_key = self._render_cache_key(sha256_file(workspace.timeline_path), renderer_fp)
            r_ok, r_reason = self._check_entry(workspace, lockfile, "render", render_key)
            statuses.append(NodeStatus("render", "render", r_ok, r_reason))

        return statuses

    def run(
        self,
        workspace: ProjectWorkspace,
        profile_name: str | None = None,
        target_stage: str = "render",
        force: bool = False,
        regenerate_script: bool = False,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> PipelineRunSummary:
        """Execute pipeline stages up to `target_stage`, caching outputs in `openframe.lock.json`."""
        if target_stage not in STAGES:
            raise ValueError(f"Unknown target stage '{target_stage}'. Valid stages: {', '.join(STAGES)}")
        target_idx = STAGES.index(target_stage)

        workspace.ensure_dirs()
        manifest = workspace.load_manifest()
        resolved_profile_name, profile = workspace.resolve_profile(profile_name)
        lockfile = workspace.load_lockfile(manifest.slug)
        summary = PipelineRunSummary(profile_name=resolved_profile_name, target_stage=target_stage)

        existing_scenes = workspace.load_scenes()
        scene_count = max(1, len(existing_scenes))
        total_steps = 0
        if target_idx >= STAGES.index("research"):
            total_steps += 1
        if target_idx >= STAGES.index("script"):
            total_steps += 1
        if target_idx >= STAGES.index("narration"):
            total_steps += scene_count
        if target_idx >= STAGES.index("visuals"):
            total_steps += scene_count
        if target_idx >= STAGES.index("timeline"):
            total_steps += 1
        if target_idx >= STAGES.index("render"):
            total_steps += 1
        completed = 0

        def emit_start(node_id: str, stage: str) -> None:
            if on_event is not None:
                on_event({"type": "node_started", "node_id": node_id, "stage": stage})

        def emit_finish(status: NodeStatus) -> None:
            nonlocal completed, total_steps
            completed += 1
            total_steps = max(total_steps, completed)
            summary.nodes.append(status)
            if on_event is not None:
                on_event(
                    {
                        "type": "node_finished",
                        "node_id": status.node_id,
                        "stage": status.stage,
                        "cached": status.cached,
                        "reason": status.reason,
                        "completed": completed,
                        "total": total_steps,
                    }
                )

        # Stage 1: research
        emit_start("research", "research")
        brief = workspace.load_research_brief()
        if brief is None or regenerate_script:
            text_provider = self.providers.create_text(profile.text, workspace.root)
            brief = text_provider.generate_research(manifest.topic or manifest.name)
            workspace.save_research_brief(brief)
            r_key = self._research_cache_key(workspace) or ""
            rel_brief = workspace.relpath(workspace.research_brief_path)
            lockfile.nodes["research"] = NodeLockEntry(
                node_id="research",
                stage="research",
                cache_key=r_key,
                provider=profile.text.provider,
                outputs={rel_brief: sha256_file(workspace.research_brief_path)},
                updated_at=_utc_now_iso(),
            )
            emit_finish(NodeStatus("research", "research", False, "generated"))
        else:
            r_key = self._research_cache_key(workspace) or ""
            ok, reason = self._check_entry(workspace, lockfile, "research", r_key)
            if not ok:
                rel_brief = workspace.relpath(workspace.research_brief_path)
                lockfile.nodes["research"] = NodeLockEntry(
                    node_id="research",
                    stage="research",
                    cache_key=r_key,
                    provider="workspace",
                    outputs={rel_brief: sha256_file(workspace.research_brief_path)},
                    updated_at=_utc_now_iso(),
                )
                emit_finish(NodeStatus("research", "research", True, "indexed existing brief"))
            else:
                emit_finish(NodeStatus("research", "research", True, reason))

        workspace.save_lockfile(lockfile)
        if target_idx < STAGES.index("script"):
            return summary

        # Stage 2: script
        emit_start("script", "script")
        scenes = workspace.load_scenes()
        if not scenes or regenerate_script:
            text_provider = self.providers.create_text(profile.text, workspace.root)
            narrative, scenes = text_provider.generate_scenes(manifest.topic or manifest.name, brief)
            workspace.save_narrative(narrative)
            workspace.save_scenes(scenes, clear_existing=regenerate_script)
            if len(scenes) != scene_count:
                delta = len(scenes) - scene_count
                if target_idx >= STAGES.index("narration"):
                    total_steps += delta
                if target_idx >= STAGES.index("visuals"):
                    total_steps += delta
                scene_count = len(scenes)
            s_key = self._script_cache_key(scenes) or ""
            outputs: dict[str, str] = {}
            if workspace.narrative_path.is_file():
                outputs[workspace.relpath(workspace.narrative_path)] = sha256_file(workspace.narrative_path)
            lockfile.nodes["script"] = NodeLockEntry(
                node_id="script",
                stage="script",
                cache_key=s_key,
                provider=profile.text.provider,
                outputs=outputs,
                updated_at=_utc_now_iso(),
                metadata={"scene_count": len(scenes)},
            )
            emit_finish(NodeStatus("script", "script", False, "generated"))
        else:
            s_key = self._script_cache_key(scenes) or ""
            ok, reason = self._check_entry(workspace, lockfile, "script", s_key)
            if not ok:
                outputs = {}
                if workspace.narrative_path.is_file():
                    outputs[workspace.relpath(workspace.narrative_path)] = sha256_file(workspace.narrative_path)
                lockfile.nodes["script"] = NodeLockEntry(
                    node_id="script",
                    stage="script",
                    cache_key=s_key,
                    provider="workspace",
                    outputs=outputs,
                    updated_at=_utc_now_iso(),
                    metadata={"scene_count": len(scenes)},
                )
                emit_finish(NodeStatus("script", "script", True, "indexed existing scenes"))
            else:
                emit_finish(NodeStatus("script", "script", True, reason))

        workspace.save_lockfile(lockfile)
        if target_idx < STAGES.index("narration"):
            return summary

        # Stage 3: narration (speech synthesis + word alignment)
        speech_provider = self.providers.create_speech(profile.speech, workspace.root)
        align_provider = self.providers.create_alignment(profile.alignment, workspace.root)
        speech_fp = speech_provider.config_fingerprint()
        align_fp = align_provider.config_fingerprint()

        audio_durations: dict[str, float] = {}
        alignments: dict[str, list[WordTiming]] = {}
        alignment_hashes: dict[str, str] = {}
        scene_paths = {scene.id: path for scene, path in zip(scenes, workspace.scene_files(), strict=True)}

        for scene in scenes:
            node_id = f"narration:{scene.id}"
            emit_start(node_id, "narration")
            n_key = self._narration_cache_key(manifest, scene, speech_fp, align_fp)
            ok, reason = self._check_entry(workspace, lockfile, node_id, n_key)
            take_id = n_key[:8]

            if ok and not force:
                entry = lockfile.nodes[node_id]
                audio_durations[scene.id] = float(entry.metadata["duration_sec"])
                align_rel = next(p for p in entry.outputs if p.endswith(".align.json"))
                audio_rel = next(p for p in entry.outputs if not p.endswith(".align.json"))
                align_path = workspace.root / align_rel
                alignment_hashes[scene.id] = entry.outputs[align_rel]
                raw_align = json.loads(align_path.read_text(encoding="utf-8"))
                alignments[scene.id] = [WordTiming.model_validate(item) for item in raw_align]
                active_audio = scene.get_active_audio_take()
                if active_audio is None or active_audio.asset_path != audio_rel:
                    effective_voice = scene.voice or manifest.style.voice
                    scene.upsert_audio_take(
                        TakeRecord(
                            take_id=take_id,
                            asset_path=audio_rel,
                            sha256=entry.outputs[audio_rel],
                            provider=entry.provider,
                            created_at=entry.updated_at,
                            metadata={
                                "duration_sec": audio_durations[scene.id],
                                "align_path": align_rel,
                                "voice": effective_voice,
                            },
                        )
                    )
                    workspace.save_scene(scene, path=scene_paths[scene.id])
                emit_finish(NodeStatus(node_id, "narration", True, reason))
                continue

            audio_path = workspace.audio_assets_dir / f"{scene.id}_{take_id}.wav"
            align_path = self._alignment_path_for_audio(audio_path)
            effective_voice = scene.voice or manifest.style.voice
            speech_res = speech_provider.synthesize(scene.narration, effective_voice, audio_path)
            duration_sec = speech_res.duration_sec
            if duration_sec <= 0:
                duration_sec, _ = probe_audio_duration(audio_path)
            words = align_provider.align(audio_path, scene.narration, duration_sec)
            align_path.write_text(
                json.dumps([w.model_dump(mode="json") for w in words], indent=2) + "\n",
                encoding="utf-8",
            )

            audio_rel = workspace.relpath(audio_path)
            align_rel = workspace.relpath(align_path)
            audio_sha = sha256_file(audio_path)
            align_sha = sha256_file(align_path)
            now = _utc_now_iso()

            scene.upsert_audio_take(
                TakeRecord(
                    take_id=take_id,
                    asset_path=audio_rel,
                    sha256=audio_sha,
                    provider=f"{profile.speech.provider}+{profile.alignment.provider}",
                    created_at=now,
                    metadata={
                        "duration_sec": duration_sec,
                        "sample_rate": speech_res.sample_rate,
                        "align_path": align_rel,
                        "voice": effective_voice,
                    },
                )
            )
            workspace.save_scene(scene, path=scene_paths[scene.id])

            lockfile.nodes[node_id] = NodeLockEntry(
                node_id=node_id,
                stage="narration",
                cache_key=n_key,
                provider=f"{profile.speech.provider}+{profile.alignment.provider}",
                outputs={audio_rel: audio_sha, align_rel: align_sha},
                updated_at=now,
                metadata={"duration_sec": duration_sec, "word_count": len(words)},
            )
            audio_durations[scene.id] = duration_sec
            alignments[scene.id] = words
            alignment_hashes[scene.id] = align_sha
            emit_finish(
                NodeStatus(node_id, "narration", False, "forced" if force and ok else reason)
            )

        workspace.save_lockfile(lockfile)
        if target_idx < STAGES.index("visuals"):
            return summary

        # Stage 4: visuals
        image_provider = self.providers.create_image(profile.image, workspace.root)
        image_fp = image_provider.config_fingerprint()

        for scene in scenes:
            node_id = f"visuals:{scene.id}"
            emit_start(node_id, "visuals")
            v_key = self._visuals_cache_key(manifest, scene, image_fp)
            ok, reason = self._check_entry(workspace, lockfile, node_id, v_key)
            take_id = v_key[:8]

            if ok and not force:
                entry = lockfile.nodes[node_id]
                image_rel = next(iter(entry.outputs))
                active_image = scene.get_active_image_take()
                if active_image is None or active_image.asset_path != image_rel:
                    scene.upsert_image_take(
                        TakeRecord(
                            take_id=take_id,
                            asset_path=image_rel,
                            sha256=entry.outputs[image_rel],
                            provider=entry.provider,
                            created_at=entry.updated_at,
                            metadata=entry.metadata,
                        )
                    )
                    workspace.save_scene(scene, path=scene_paths[scene.id])
                emit_finish(NodeStatus(node_id, "visuals", True, reason))
                continue

            image_path = workspace.image_assets_dir / f"{scene.id}_{take_id}.png"
            effective_neg = (
                scene.negative_prompt if scene.negative_prompt is not None else manifest.style.negative_prompt
            )
            req = ImageRequest(
                prompt=scene.visual_prompt,
                negative_prompt=effective_neg,
                seed=scene.seed,
                width=manifest.resolution.width,
                height=manifest.resolution.height,
                scene_title=scene.title,
                style=manifest.style.visual_style,
            )
            img_res = image_provider.generate(req, image_path)
            image_rel = workspace.relpath(image_path)
            image_sha = sha256_file(image_path)
            now = _utc_now_iso()

            scene.upsert_image_take(
                TakeRecord(
                    take_id=take_id,
                    asset_path=image_rel,
                    sha256=image_sha,
                    provider=profile.image.provider,
                    created_at=now,
                    metadata={"width": img_res.width, "height": img_res.height, **img_res.metadata},
                )
            )
            workspace.save_scene(scene, path=scene_paths[scene.id])

            lockfile.nodes[node_id] = NodeLockEntry(
                node_id=node_id,
                stage="visuals",
                cache_key=v_key,
                provider=profile.image.provider,
                outputs={image_rel: image_sha},
                updated_at=now,
                metadata={"width": img_res.width, "height": img_res.height, "seed": scene.seed},
            )
            emit_finish(
                NodeStatus(node_id, "visuals", False, "forced" if force and ok else reason)
            )

        workspace.save_lockfile(lockfile)
        if target_idx < STAGES.index("timeline"):
            return summary

        # Stage 5: timeline
        emit_start("timeline", "timeline")
        t_key = self._timeline_cache_key(manifest, scenes, audio_durations, alignment_hashes)
        t_ok, t_reason = self._check_entry(workspace, lockfile, "timeline", t_key)
        if t_ok and not force:
            timeline = workspace.load_timeline()
            emit_finish(NodeStatus("timeline", "timeline", True, t_reason))
        else:
            timeline = build_timeline(manifest, scenes, alignments, audio_durations)
            workspace.save_timeline(timeline)
            t_rel = workspace.relpath(workspace.timeline_path)
            lockfile.nodes["timeline"] = NodeLockEntry(
                node_id="timeline",
                stage="timeline",
                cache_key=t_key,
                provider="openframe-timeline-builder",
                outputs={t_rel: sha256_file(workspace.timeline_path)},
                updated_at=_utc_now_iso(),
                metadata={"total_duration_sec": timeline.total_duration_sec, "clip_count": len(timeline.video_track)},
            )
            emit_finish(
                NodeStatus("timeline", "timeline", False, "forced" if force and t_ok else t_reason)
            )

        summary.timeline_path = workspace.timeline_path
        workspace.save_lockfile(lockfile)
        if target_idx < STAGES.index("render"):
            return summary

        assert timeline is not None
        # Stage 6: render
        emit_start("render", "render")
        renderer = self.renderers.create(profile.renderer)
        render_key = self._render_cache_key(sha256_file(workspace.timeline_path), renderer.config_fingerprint())
        rend_ok, rend_reason = self._check_entry(workspace, lockfile, "render", render_key)
        if rend_ok and not force:
            entry = lockfile.nodes["render"]
            for rel_path in entry.outputs:
                if rel_path.endswith(".mp4"):
                    summary.video_path = workspace.root / rel_path
                elif rel_path.endswith(".srt"):
                    summary.captions_path = workspace.root / rel_path
            emit_finish(NodeStatus("render", "render", True, rend_reason))
        else:
            result = renderer.render(timeline, workspace.root, workspace.exports_dir)
            outputs = {workspace.relpath(result.video_path): sha256_file(result.video_path)}
            if result.captions_path and result.captions_path.is_file():
                outputs[workspace.relpath(result.captions_path)] = sha256_file(result.captions_path)
            lockfile.nodes["render"] = NodeLockEntry(
                node_id="render",
                stage="render",
                cache_key=render_key,
                provider=profile.renderer.provider,
                outputs=outputs,
                updated_at=_utc_now_iso(),
                metadata=result.metadata,
            )
            summary.video_path = result.video_path
            summary.captions_path = result.captions_path
            emit_finish(
                NodeStatus("render", "render", False, "forced" if force and rend_ok else rend_reason)
            )

        workspace.save_lockfile(lockfile)
        return summary

    def _try_rebuild_timeline(
        self,
        workspace: ProjectWorkspace,
        manifest: ProjectManifest,
        lockfile: Lockfile,
    ) -> TimelineIR | None:
        """Rebuild `timeline.json` if every scene has active audio + alignment + image files on disk."""
        scenes = workspace.load_scenes()
        if not scenes:
            return None

        audio_durations: dict[str, float] = {}
        alignments: dict[str, list[WordTiming]] = {}
        alignment_hashes: dict[str, str] = {}

        for scene in scenes:
            audio_take = scene.get_active_audio_take()
            image_take = scene.get_active_image_take()
            if audio_take is None or image_take is None:
                return None

            audio_path = workspace.root / audio_take.asset_path
            image_path = workspace.root / image_take.asset_path
            if not audio_path.is_file() or not image_path.is_file():
                return None

            align_rel = str(
                audio_take.metadata.get("align_path")
                or Path(audio_take.asset_path).with_suffix(".align.json").as_posix()
            )
            align_path = workspace.root / align_rel
            if not align_path.is_file():
                return None

            raw_dur = audio_take.metadata.get("duration_sec")
            if raw_dur is None or float(raw_dur) <= 0.0:
                dur, _ = probe_audio_duration(audio_path)
            else:
                dur = float(raw_dur)
            audio_durations[scene.id] = dur
            raw_align = json.loads(align_path.read_text(encoding="utf-8"))
            alignments[scene.id] = [WordTiming.model_validate(item) for item in raw_align]
            alignment_hashes[scene.id] = sha256_file(align_path)

        timeline = build_timeline(manifest, scenes, alignments, audio_durations)
        workspace.save_timeline(timeline)
        t_rel = workspace.relpath(workspace.timeline_path)
        t_key = self._timeline_cache_key(manifest, scenes, audio_durations, alignment_hashes)
        lockfile.nodes["timeline"] = NodeLockEntry(
            node_id="timeline",
            stage="timeline",
            cache_key=t_key,
            provider="openframe-timeline-builder",
            outputs={t_rel: sha256_file(workspace.timeline_path)},
            updated_at=_utc_now_iso(),
            metadata={
                "total_duration_sec": timeline.total_duration_sec,
                "clip_count": len(timeline.video_track),
            },
        )
        return timeline

    def _find_scene(self, workspace: ProjectWorkspace, scene_id: str) -> tuple[SceneSpec, Path]:
        scenes = workspace.load_scenes()
        for scene, path in zip(scenes, workspace.scene_files(), strict=True):
            if scene.id == scene_id:
                return scene, path
        raise KeyError(f"Scene '{scene_id}' not found in {workspace.scenes_dir}.")

    def generate_scene_take(
        self,
        workspace: ProjectWorkspace,
        scene_id: str,
        kind: Literal["image", "audio"],
        profile_name: str | None = None,
        seed: int | None = None,
        voice: str | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> SceneSpec:
        """Generate a new non-destructive image or audio take for a single scene."""
        workspace.ensure_dirs()
        manifest = workspace.load_manifest()
        _, profile = workspace.resolve_profile(profile_name)
        lockfile = workspace.load_lockfile(manifest.slug)
        scene, scene_path = self._find_scene(workspace, scene_id)

        stage = "visuals" if kind == "image" else "narration"
        node_id = f"{stage}:{scene.id}"
        if on_event is not None:
            on_event({"type": "node_started", "node_id": node_id, "stage": stage})

        if kind == "image":
            image_provider = self.providers.create_image(profile.image, workspace.root)
            image_fp = image_provider.config_fingerprint()
            if seed is not None:
                scene.seed = seed
            elif scene.image_takes:
                existing_seeds = {
                    int(take.metadata["seed"])
                    for take in scene.image_takes
                    if "seed" in take.metadata
                }
                if scene.seed in existing_seeds:
                    scene.seed = scene.seed + 1

            v_key = self._visuals_cache_key(manifest, scene, image_fp)
            take_id = v_key[:8]
            image_path = workspace.image_assets_dir / f"{scene.id}_{take_id}.png"
            effective_neg = (
                scene.negative_prompt if scene.negative_prompt is not None else manifest.style.negative_prompt
            )
            req = ImageRequest(
                prompt=scene.visual_prompt,
                negative_prompt=effective_neg,
                seed=scene.seed,
                width=manifest.resolution.width,
                height=manifest.resolution.height,
                scene_title=scene.title,
                style=manifest.style.visual_style,
            )
            img_res = image_provider.generate(req, image_path)
            image_rel = workspace.relpath(image_path)
            image_sha = sha256_file(image_path)
            now = _utc_now_iso()

            scene.upsert_image_take(
                TakeRecord(
                    take_id=take_id,
                    asset_path=image_rel,
                    sha256=image_sha,
                    provider=profile.image.provider,
                    created_at=now,
                    metadata={"width": img_res.width, "height": img_res.height, **img_res.metadata},
                )
            )
            workspace.save_scene(scene, path=scene_path)
            lockfile.nodes[node_id] = NodeLockEntry(
                node_id=node_id,
                stage="visuals",
                cache_key=v_key,
                provider=profile.image.provider,
                outputs={image_rel: image_sha},
                updated_at=now,
                metadata={"width": img_res.width, "height": img_res.height, "seed": scene.seed},
            )
        else:
            speech_provider = self.providers.create_speech(profile.speech, workspace.root)
            align_provider = self.providers.create_alignment(profile.alignment, workspace.root)
            speech_fp = speech_provider.config_fingerprint()
            align_fp = align_provider.config_fingerprint()
            if voice is not None:
                scene.voice = voice

            n_key = self._narration_cache_key(manifest, scene, speech_fp, align_fp)
            take_id = n_key[:8]
            existing_ids = {take.take_id for take in scene.audio_takes}
            if take_id in existing_ids:
                take_id = sha256_data({"base": n_key, "take_index": len(scene.audio_takes) + 1})[:8]

            audio_path = workspace.audio_assets_dir / f"{scene.id}_{take_id}.wav"
            align_path = self._alignment_path_for_audio(audio_path)
            effective_voice = scene.voice or manifest.style.voice
            speech_res = speech_provider.synthesize(scene.narration, effective_voice, audio_path)
            duration_sec = speech_res.duration_sec
            if duration_sec <= 0:
                duration_sec, _ = probe_audio_duration(audio_path)
            words = align_provider.align(audio_path, scene.narration, duration_sec)
            align_path.write_text(
                json.dumps([w.model_dump(mode="json") for w in words], indent=2) + "\n",
                encoding="utf-8",
            )

            audio_rel = workspace.relpath(audio_path)
            align_rel = workspace.relpath(align_path)
            audio_sha = sha256_file(audio_path)
            align_sha = sha256_file(align_path)
            now = _utc_now_iso()

            scene.upsert_audio_take(
                TakeRecord(
                    take_id=take_id,
                    asset_path=audio_rel,
                    sha256=audio_sha,
                    provider=f"{profile.speech.provider}+{profile.alignment.provider}",
                    created_at=now,
                    metadata={
                        "duration_sec": duration_sec,
                        "sample_rate": speech_res.sample_rate,
                        "align_path": align_rel,
                        "voice": effective_voice,
                    },
                )
            )
            workspace.save_scene(scene, path=scene_path)
            lockfile.nodes[node_id] = NodeLockEntry(
                node_id=node_id,
                stage="narration",
                cache_key=n_key,
                provider=f"{profile.speech.provider}+{profile.alignment.provider}",
                outputs={audio_rel: audio_sha, align_rel: align_sha},
                updated_at=now,
                metadata={"duration_sec": duration_sec, "word_count": len(words)},
            )

        self._try_rebuild_timeline(workspace, manifest, lockfile)
        workspace.save_lockfile(lockfile)

        if on_event is not None:
            on_event(
                {
                    "type": "node_finished",
                    "node_id": node_id,
                    "stage": stage,
                    "cached": False,
                    "reason": f"generated {kind} take",
                    "completed": 1,
                    "total": 1,
                }
            )
        return scene

    def select_scene_take(
        self,
        workspace: ProjectWorkspace,
        scene_id: str,
        kind: Literal["image", "audio"],
        take_id: str,
        profile_name: str | None = None,
    ) -> SceneSpec:
        """Switch the active image or audio take for a scene without deleting alternate takes."""
        manifest = workspace.load_manifest()
        _, profile = workspace.resolve_profile(profile_name)
        lockfile = workspace.load_lockfile(manifest.slug)
        scene, scene_path = self._find_scene(workspace, scene_id)

        takes = scene.image_takes if kind == "image" else scene.audio_takes
        target_take = next((t for t in takes if t.take_id == take_id), None)
        if target_take is None:
            raise KeyError(f"{kind.capitalize()} take '{take_id}' not found on scene '{scene_id}'.")

        asset_file = workspace.root / target_take.asset_path
        if not asset_file.is_file():
            raise FileNotFoundError(f"Take asset file not found on disk: {target_take.asset_path}")

        now = _utc_now_iso()
        if kind == "image":
            scene.active_image_take = take_id
            if "seed" in target_take.metadata:
                scene.seed = int(target_take.metadata["seed"])
            image_provider = self.providers.create_image(profile.image, workspace.root)
            v_key = self._visuals_cache_key(manifest, scene, image_provider.config_fingerprint())
            lockfile.nodes[f"visuals:{scene.id}"] = NodeLockEntry(
                node_id=f"visuals:{scene.id}",
                stage="visuals",
                cache_key=v_key,
                provider=target_take.provider,
                outputs={target_take.asset_path: target_take.sha256},
                updated_at=now,
                metadata={
                    "width": target_take.metadata.get("width", manifest.resolution.width),
                    "height": target_take.metadata.get("height", manifest.resolution.height),
                    "seed": scene.seed,
                },
            )
        else:
            scene.active_audio_take = take_id
            if "voice" in target_take.metadata and scene.voice is not None:
                scene.voice = str(target_take.metadata["voice"])
            align_rel = str(
                target_take.metadata.get("align_path")
                or Path(target_take.asset_path).with_suffix(".align.json").as_posix()
            )
            align_file = workspace.root / align_rel
            if not align_file.is_file():
                raise FileNotFoundError(f"Audio alignment file not found on disk: {align_rel}")
            raw_dur = target_take.metadata.get("duration_sec")
            if raw_dur is None or float(raw_dur) <= 0.0:
                dur, _ = probe_audio_duration(asset_file)
            else:
                dur = float(raw_dur)
            speech_provider = self.providers.create_speech(profile.speech, workspace.root)
            align_provider = self.providers.create_alignment(profile.alignment, workspace.root)
            n_key = self._narration_cache_key(
                manifest,
                scene,
                speech_provider.config_fingerprint(),
                align_provider.config_fingerprint(),
            )
            lockfile.nodes[f"narration:{scene.id}"] = NodeLockEntry(
                node_id=f"narration:{scene.id}",
                stage="narration",
                cache_key=n_key,
                provider=target_take.provider,
                outputs={
                    target_take.asset_path: target_take.sha256,
                    align_rel: sha256_file(align_file),
                },
                updated_at=now,
                metadata={"duration_sec": dur},
            )

        workspace.save_scene(scene, path=scene_path)
        self._try_rebuild_timeline(workspace, manifest, lockfile)
        workspace.save_lockfile(lockfile)
        return scene
