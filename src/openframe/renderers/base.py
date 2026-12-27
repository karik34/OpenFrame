"""Renderer abstract interface for OpenFrame."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openframe.schemas.timeline import TimelineIR


@dataclass(frozen=True)
class RenderResult:
    """Artifacts produced by a Renderer backend."""

    video_path: Path
    captions_path: Path | None
    duration_sec: float
    metadata: dict[str, Any] = field(default_factory=dict)


class Renderer(ABC):
    """Compiles a renderer-agnostic `TimelineIR` into video/export artifacts."""

    @abstractmethod
    def config_fingerprint(self) -> dict[str, Any]:
        """Return non-secret deterministic renderer settings included in DAG cache keys."""

    @abstractmethod
    def render(self, timeline: TimelineIR, project_root: Path, output_dir: Path) -> RenderResult:
        """Render `timeline` using assets rooted at `project_root` into `output_dir`."""
