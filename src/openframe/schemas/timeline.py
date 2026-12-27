"""Canonical Timeline IR schemas decoupled from any specific renderer."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from openframe.schemas.project import MotionPreset, Resolution, TransitionType


class WordTiming(BaseModel):
    """Word-level alignment timestamp relative to a single narration clip."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(description="Tokenized word text.")
    start_sec: float = Field(ge=0.0, description="Start time in seconds relative to clip start.")
    end_sec: float = Field(ge=0.0, description="End time in seconds relative to clip start.")


class CaptionCue(BaseModel):
    """Subtitle cue anchored on the global timeline."""

    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=1, description="1-based SubRip cue index.")
    start_sec: float = Field(ge=0.0, description="Global cue start time in seconds.")
    end_sec: float = Field(ge=0.0, description="Global cue end time in seconds.")
    text: str = Field(description="Display text for this caption cue.")


class VideoClip(BaseModel):
    """Visual clip placed on the canonical video track."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Clip identifier.")
    scene_id: str = Field(description="Source scene slug.")
    asset_path: str = Field(description="Project-relative POSIX path to visual asset.")
    start_sec: float = Field(ge=0.0, description="Global clip start time in seconds.")
    duration_sec: float = Field(gt=0.0, description="Clip duration in seconds.")
    motion: MotionPreset = Field(default=MotionPreset.ZOOM_IN, description="Camera motion preset.")
    transition: TransitionType = Field(default=TransitionType.CUT, description="Entering transition.")


class AudioClip(BaseModel):
    """Audio clip placed on the canonical narration track."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Clip identifier.")
    scene_id: str = Field(description="Source scene slug.")
    asset_path: str = Field(description="Project-relative POSIX path to audio asset.")
    start_sec: float = Field(ge=0.0, description="Global clip start time in seconds.")
    duration_sec: float = Field(gt=0.0, description="Audio duration in seconds.")
    gain_db: float = Field(default=0.0, description="Gain adjustment in decibels.")


class TimelineIR(BaseModel):
    """Renderer-agnostic intermediate representation (`timeline.json`)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="0.1", description="Timeline IR schema version.")
    project_slug: str = Field(description="Owning project slug.")
    fps: int = Field(ge=1, le=120, description="Timeline frame rate.")
    resolution: Resolution = Field(description="Target canvas resolution.")
    total_duration_sec: float = Field(ge=0.0, description="Total timeline duration in seconds.")
    burn_captions: bool = Field(default=True, description="Whether renderers should burn captions into frames.")
    video_track: list[VideoClip] = Field(default_factory=list, description="Ordered visual track.")
    narration_track: list[AudioClip] = Field(default_factory=list, description="Ordered narration audio track.")
    captions: list[CaptionCue] = Field(default_factory=list, description="Timed global caption cues.")
