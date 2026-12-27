"""Capability-based provider interfaces for OpenFrame."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openframe.schemas.project import ResearchBrief, SceneSpec
from openframe.schemas.timeline import WordTiming


@dataclass(frozen=True)
class ProviderDescriptor:
    """Metadata describing a registered provider adapter."""

    name: str
    capability: str
    description: str


@dataclass(frozen=True)
class SpeechResult:
    """Output of a SpeechProvider synthesis call."""

    audio_path: Path
    duration_sec: float
    sample_rate: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ImageRequest:
    """Inputs for an ImageProvider generation request."""

    prompt: str
    negative_prompt: str
    seed: int
    width: int
    height: int
    scene_title: str = ""
    style: str = ""


@dataclass(frozen=True)
class ImageResult:
    """Output of an ImageProvider generation call."""

    image_path: Path
    width: int
    height: int
    metadata: dict[str, Any] = field(default_factory=dict)


class TextProvider(ABC):
    """Generates research briefs and structured scene breakdowns."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic settings included in DAG cache keys."""

    @abstractmethod
    def generate_research(self, topic: str) -> ResearchBrief:
        """Produce a structured research brief for `topic`."""

    @abstractmethod
    def generate_scenes(
        self,
        topic: str,
        brief: ResearchBrief,
        count: int = 3,
    ) -> tuple[str, list[SceneSpec]]:
        """Produce `(narrative_markdown, scenes)` from `topic` and `brief`."""


class SpeechProvider(ABC):
    """Synthesizes voiceover narration audio."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic settings included in DAG cache keys."""

    @abstractmethod
    def synthesize(self, text: str, voice: str, output_path: Path) -> SpeechResult:
        """Synthesize `text` to `output_path` and return audio metadata."""


class AlignmentProvider(ABC):
    """Produces word-level timestamps aligning audio to transcript text."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic settings included in DAG cache keys."""

    @abstractmethod
    def align(self, audio_path: Path, transcript: str, duration_sec: float) -> list[WordTiming]:
        """Return monotonically ordered word timings across `[0.0, duration_sec]`."""


class ImageProvider(ABC):
    """Generates keyframe or storyboard still images."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic settings included in DAG cache keys."""

    @abstractmethod
    def generate(self, request: ImageRequest, output_path: Path) -> ImageResult:
        """Generate an image matching `request` and write it to `output_path`."""


class VideoProvider(ABC):
    """Interface reserved for Milestone 3 image-to-video animation adapters."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic settings included in DAG cache keys."""

    @abstractmethod
    def animate(
        self,
        prompt: str,
        seed: int,
        duration_sec: float,
        output_path: Path,
        source_image: Path | None = None,
    ) -> Path:
        """Generate an animated video clip and write it to `output_path`."""
