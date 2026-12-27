"""Git-friendly project workspace I/O and initialization helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from openframe.schemas.lockfile import Lockfile
from openframe.schemas.profiles import ExecutionProfile, ProfilesConfig, ProviderBinding
from openframe.schemas.project import (
    MotionPreset,
    ProjectManifest,
    ResearchBrief,
    SceneSpec,
    TransitionType,
)
from openframe.schemas.timeline import TimelineIR


def slugify(text: str) -> str:
    """Convert arbitrary text into a clean lowercase filesystem slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned or "openframe-project"


def _dump_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"Expected a YAML mapping in {path}, got {type(raw).__name__}.")
    return raw


def default_profiles() -> ProfilesConfig:
    """Return the three documented starter execution profiles."""
    return ProfilesConfig(
        profiles={
            "local-mock": ExecutionProfile(
                description="Zero-GPU, 100% offline deterministic profile for instant testing and CI.",
                text=ProviderBinding(provider="mock-text"),
                speech=ProviderBinding(provider="tone-speech"),
                alignment=ProviderBinding(provider="deterministic-align"),
                image=ProviderBinding(provider="procedural-image"),
                renderer=ProviderBinding(provider="ffmpeg"),
            ),
            "local-self-hosted": ExecutionProfile(
                description=(
                    "Self-hosted local AI stack: Ollama LLM, Kokoro-FastAPI TTS (or swap to 'espeak'), "
                    "Whisper alignment server, ComfyUI workflow pack, and FFmpeg renderer."
                ),
                text=ProviderBinding(
                    provider="openai-compat-text",
                    options={
                        "base_url": "http://127.0.0.1:11434/v1",
                        "model": "llama3.2",
                    },
                ),
                speech=ProviderBinding(
                    provider="openai-compat-speech",
                    options={
                        "base_url": "http://127.0.0.1:8880/v1",
                        "model": "kokoro",
                        "voice": "af_heart",
                    },
                ),
                alignment=ProviderBinding(
                    provider="whisper-compat-align",
                    options={
                        "base_url": "http://127.0.0.1:8000/v1",
                        "model": "Systran/faster-whisper-small",
                    },
                ),
                image=ProviderBinding(
                    provider="comfyui-image",
                    options={
                        "base_url": "http://127.0.0.1:8188",
                        "workflow_dir": "workflows/comfyui/sdxl-keyframe",
                    },
                ),
                renderer=ProviderBinding(provider="ffmpeg"),
            ),
            "openai-compatible": ExecutionProfile(
                description=(
                    "Hybrid/cloud OpenAI-compatible endpoints. Secrets are never stored here; "
                    "export OPENAI_API_KEY in your shell environment before running."
                ),
                text=ProviderBinding(
                    provider="openai-compat-text",
                    options={
                        "base_url": "https://api.openai.com/v1",
                        "model": "gpt-4o-mini",
                        "api_key_env": "OPENAI_API_KEY",
                    },
                ),
                speech=ProviderBinding(
                    provider="openai-compat-speech",
                    options={
                        "base_url": "https://api.openai.com/v1",
                        "model": "tts-1",
                        "voice": "alloy",
                        "api_key_env": "OPENAI_API_KEY",
                    },
                ),
                alignment=ProviderBinding(
                    provider="whisper-compat-align",
                    options={
                        "base_url": "https://api.openai.com/v1",
                        "model": "whisper-1",
                        "api_key_env": "OPENAI_API_KEY",
                    },
                ),
                image=ProviderBinding(
                    provider="procedural-image",
                    options={},
                ),
                renderer=ProviderBinding(provider="ffmpeg"),
            ),
        }
    )


def starter_research_brief(topic: str) -> ResearchBrief:
    """Build cohesive starter research notes for newly initialized projects."""
    return ResearchBrief(
        topic=topic,
        summary=(
            f"{topic} demonstrates how open-source, modular video pipelines let creators "
            "combine reproducible scripting, local AI models, and open renderers without vendor lock-in."
        ),
        key_points=[
            "Plain-text project files keep scripts, prompts, and timelines versionable in Git.",
            "Capability interfaces let creators swap local Ollama, ComfyUI, Whisper, or cloud APIs freely.",
            "Content-addressed caching rebuilds only edited scenes for fast, deterministic iteration.",
        ],
        sources=[
            "https://github.com/karik34/OpenFrame",
        ],
    )


def starter_scenes(topic: str) -> tuple[str, list[SceneSpec]]:
    """Build three cohesive starter scenes with distinct seeds and motion presets."""
    scenes = [
        SceneSpec(
            id="01-intro",
            title="Welcome to OpenFrame",
            narration=(
                f"Meet OpenFrame, an open-source video studio built around {topic}. "
                "Every project stays in clean, human-readable files you truly own."
            ),
            visual_prompt=(
                "Minimalist creative studio desk with translucent timeline layers, warm studio lighting, "
                "clean editorial documentary composition"
            ),
            seed=101,
            motion=MotionPreset.ZOOM_IN,
            transition=TransitionType.CUT,
            padding_sec=0.25,
        ),
        SceneSpec(
            id="02-modular-workflow",
            title="Modular & Provider Agnostic",
            narration=(
                "Swap local models and cloud services through simple execution profiles. "
                "Edit one scene and only the changed assets rebuild automatically."
            ),
            visual_prompt=(
                "Interlocking geometric nodes glowing softly in teal and amber representing modular "
                "AI media adapters connected to an open timeline"
            ),
            seed=202,
            motion=MotionPreset.PAN_RIGHT,
            transition=TransitionType.CUT,
            padding_sec=0.25,
        ),
        SceneSpec(
            id="03-community-future",
            title="Built for the Community",
            narration=(
                "Developers contribute new adapters and renderers while creators share reusable "
                "workflow packs, making video production open to everyone."
            ),
            visual_prompt=(
                "Diverse open-source filmmakers and engineers collaborating across shared storyboards, "
                "hopeful cinematic wide shot, soft sunrise palette"
            ),
            seed=303,
            motion=MotionPreset.ZOOM_OUT,
            transition=TransitionType.CUT,
            padding_sec=0.35,
        ),
    ]
    narrative = render_narrative_markdown(topic, scenes)
    return narrative, scenes


def render_narrative_markdown(topic: str, scenes: list[SceneSpec]) -> str:
    """Format a master Markdown script (`script/narrative.md`) from scenes."""
    lines = [f"# {topic}", ""]
    for scene in scenes:
        lines.append(f"## {scene.id} — {scene.title}")
        lines.append("")
        lines.append(scene.narration)
        lines.append("")
        lines.append(f"> **Visual prompt:** {scene.visual_prompt}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


class ProjectWorkspace:
    """Filesystem wrapper around an OpenFrame project directory."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    @property
    def manifest_path(self) -> Path:
        return self.root / "openframe.yaml"

    @property
    def profiles_path(self) -> Path:
        return self.root / "profiles.yaml"

    @property
    def research_dir(self) -> Path:
        return self.root / "research"

    @property
    def research_brief_path(self) -> Path:
        return self.research_dir / "brief.yaml"

    @property
    def script_dir(self) -> Path:
        return self.root / "script"

    @property
    def narrative_path(self) -> Path:
        return self.script_dir / "narrative.md"

    @property
    def scenes_dir(self) -> Path:
        return self.root / "scenes"

    @property
    def assets_dir(self) -> Path:
        return self.root / "assets"

    @property
    def audio_assets_dir(self) -> Path:
        return self.assets_dir / "audio"

    @property
    def image_assets_dir(self) -> Path:
        return self.assets_dir / "images"

    @property
    def timeline_path(self) -> Path:
        return self.root / "timeline.json"

    @property
    def lockfile_path(self) -> Path:
        return self.root / "openframe.lock.json"

    @property
    def exports_dir(self) -> Path:
        return self.root / "exports"

    def ensure_dirs(self) -> None:
        for directory in (
            self.root,
            self.research_dir,
            self.script_dir,
            self.scenes_dir,
            self.audio_assets_dir,
            self.image_assets_dir,
            self.exports_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def relpath(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def load_manifest(self) -> ProjectManifest:
        if not self.manifest_path.is_file():
            raise FileNotFoundError(f"Missing project manifest: {self.manifest_path}")
        return ProjectManifest.model_validate(_load_yaml(self.manifest_path))

    def save_manifest(self, manifest: ProjectManifest) -> None:
        _dump_yaml(self.manifest_path, manifest.model_dump(mode="json"))

    def load_profiles(self) -> ProfilesConfig:
        if not self.profiles_path.is_file():
            raise FileNotFoundError(f"Missing profiles config: {self.profiles_path}")
        return ProfilesConfig.model_validate(_load_yaml(self.profiles_path))

    def save_profiles(self, profiles: ProfilesConfig) -> None:
        _dump_yaml(self.profiles_path, profiles.model_dump(mode="json"))

    def resolve_profile(self, profile_name: str | None = None) -> tuple[str, ExecutionProfile]:
        manifest = self.load_manifest()
        profiles_cfg = self.load_profiles()
        selected = profile_name or manifest.default_profile
        if selected not in profiles_cfg.profiles:
            available = ", ".join(sorted(profiles_cfg.profiles)) or "(none)"
            raise KeyError(f"Profile '{selected}' not found in {self.profiles_path}. Available: {available}")
        return selected, profiles_cfg.profiles[selected]

    def load_research_brief(self) -> ResearchBrief | None:
        if not self.research_brief_path.is_file():
            return None
        return ResearchBrief.model_validate(_load_yaml(self.research_brief_path))

    def save_research_brief(self, brief: ResearchBrief) -> None:
        _dump_yaml(self.research_brief_path, brief.model_dump(mode="json"))

    def save_narrative(self, markdown: str) -> None:
        self.script_dir.mkdir(parents=True, exist_ok=True)
        self.narrative_path.write_text(markdown, encoding="utf-8")

    def scene_files(self) -> list[Path]:
        if not self.scenes_dir.is_dir():
            return []
        return sorted(
            p for p in self.scenes_dir.iterdir() if p.is_file() and p.suffix in {".yaml", ".yml"}
        )

    def load_scenes(self) -> list[SceneSpec]:
        return [SceneSpec.model_validate(_load_yaml(path)) for path in self.scene_files()]

    def scene_path(self, scene_id: str) -> Path:
        return self.scenes_dir / f"{scene_id}.yaml"

    def save_scene(self, scene: SceneSpec, path: Path | None = None) -> Path:
        target = path or self.scene_path(scene.id)
        _dump_yaml(target, scene.model_dump(mode="json"))
        return target

    def save_scenes(self, scenes: list[SceneSpec], *, clear_existing: bool = False) -> None:
        self.scenes_dir.mkdir(parents=True, exist_ok=True)
        if clear_existing:
            for existing in self.scene_files():
                existing.unlink()
        for scene in scenes:
            self.save_scene(scene)

    def load_timeline(self) -> TimelineIR | None:
        if not self.timeline_path.is_file():
            return None
        raw = json.loads(self.timeline_path.read_text(encoding="utf-8"))
        return TimelineIR.model_validate(raw)

    def save_timeline(self, timeline: TimelineIR) -> None:
        self.timeline_path.write_text(
            json.dumps(timeline.model_dump(mode="json"), indent=2) + "\n",
            encoding="utf-8",
        )

    def load_lockfile(self, project_slug: str) -> Lockfile:
        if not self.lockfile_path.is_file():
            return Lockfile(project_slug=project_slug)
        raw = json.loads(self.lockfile_path.read_text(encoding="utf-8"))
        return Lockfile.model_validate(raw)

    def save_lockfile(self, lockfile: Lockfile) -> None:
        self.lockfile_path.write_text(
            json.dumps(lockfile.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def validate(self) -> list[str]:
        """Validate all declarative project files and return human-readable checks."""
        manifest = self.load_manifest()
        profiles = self.load_profiles()
        if manifest.default_profile not in profiles.profiles:
            raise ValueError(
                f"default_profile '{manifest.default_profile}' is not defined in {self.profiles_path}"
            )
        scenes = self.load_scenes()
        seen_ids: set[str] = set()
        for scene in scenes:
            if scene.id in seen_ids:
                raise ValueError(f"Duplicate scene id '{scene.id}' found in {self.scenes_dir}")
            seen_ids.add(scene.id)
        brief = self.load_research_brief()
        summary = [
            f"Manifest OK: {manifest.name} ({manifest.slug}), {manifest.resolution.width}x{manifest.resolution.height} @ {manifest.fps}fps",
            f"Profiles OK: {', '.join(sorted(profiles.profiles))}",
            f"Research OK: {'present' if brief else 'missing (will be generated during build)'}",
            f"Scenes OK: {len(scenes)} scene(s)",
        ]
        return summary


def init_project(
    target_dir: Path,
    title: str,
    topic: str | None = None,
    empty_scenes: bool = False,
) -> ProjectWorkspace:
    """Scaffold a new Git-friendly OpenFrame project directory."""
    workspace = ProjectWorkspace(target_dir)
    workspace.ensure_dirs()

    project_slug = slugify(title)
    effective_topic = (topic or title).strip()

    manifest = ProjectManifest(
        name=title.strip(),
        slug=project_slug,
        topic=effective_topic,
    )
    workspace.save_manifest(manifest)
    workspace.save_profiles(default_profiles())

    if not empty_scenes:
        brief = starter_research_brief(effective_topic)
        narrative, scenes = starter_scenes(effective_topic)
        workspace.save_research_brief(brief)
        workspace.save_narrative(narrative)
        workspace.save_scenes(scenes)

    return workspace
