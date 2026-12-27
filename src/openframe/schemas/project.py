"""Project manifest, scene, research, and take schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MotionPreset(StrEnum):
    """Camera motion applied to keyframe stills during rendering."""

    STATIC = "static"
    ZOOM_IN = "zoom_in"
    ZOOM_OUT = "zoom_out"
    PAN_LEFT = "pan_left"
    PAN_RIGHT = "pan_right"


class TransitionType(StrEnum):
    """Transition entering a video clip on the timeline."""

    CUT = "cut"
    CROSSFADE = "crossfade"


class Resolution(BaseModel):
    """Output video dimensions validated for H.264 yuv420p compatibility."""

    model_config = ConfigDict(extra="forbid")

    width: int = Field(default=1280, description="Output frame width in pixels (positive even integer).")
    height: int = Field(default=720, description="Output frame height in pixels (positive even integer).")

    @field_validator("width", "height")
    @classmethod
    def _validate_even_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Resolution dimensions must be positive integers.")
        if value % 2 != 0:
            raise ValueError("Resolution dimensions must be even integers for yuv420p H.264 encoding.")
        return value


class StyleConfig(BaseModel):
    """Default visual, audio, and caption styling applied across scenes."""

    model_config = ConfigDict(extra="forbid")

    visual_style: str = Field(default="", description="Shared style prefix/suffix appended to visual prompts.")
    negative_prompt: str = Field(
        default="blurry, watermark, distorted, low quality",
        description="Default negative prompt for image/video generation.",
    )
    voice: str = Field(default="default", description="Default narrator voice identifier.")
    burn_captions: bool = Field(default=True, description="Burn captions directly into rendered video frames.")


class TakeRecord(BaseModel):
    """Non-destructive record of a generated media take."""

    model_config = ConfigDict(extra="forbid")

    take_id: str = Field(description="Stable take identifier (derived from short cache key).")
    asset_path: str = Field(description="Project-relative POSIX path to the generated asset.")
    sha256: str = Field(description="Hex SHA-256 hash of the generated asset file.")
    provider: str = Field(description="Identifier of the provider adapter that generated this take.")
    created_at: str = Field(description="ISO-8601 UTC timestamp when this take was generated.")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Optional non-secret provider metadata.")


class SceneSpec(BaseModel):
    """Declarative specification for a single scene (`scenes/*.yaml`)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Unique scene slug (e.g. '01-intro').")
    title: str = Field(description="Human-readable scene title.")
    narration: str = Field(description="Voiceover narration text for this scene.")
    visual_prompt: str = Field(description="Prompt describing the keyframe visual for this scene.")
    negative_prompt: str | None = Field(default=None, description="Optional scene-level negative prompt override.")
    seed: int = Field(default=42, ge=0, description="Deterministic generation seed for visual assets.")
    motion: MotionPreset = Field(default=MotionPreset.ZOOM_IN, description="Ken Burns camera motion preset.")
    transition: TransitionType = Field(default=TransitionType.CUT, description="Transition entering this scene.")
    padding_sec: float = Field(default=0.25, ge=0.0, description="Tail pause in seconds after narration ends.")
    voice: str | None = Field(default=None, description="Optional scene-level voice override.")
    active_audio_take: str | None = Field(default=None, description="Currently selected audio take ID.")
    active_image_take: str | None = Field(default=None, description="Currently selected image take ID.")
    audio_takes: list[TakeRecord] = Field(default_factory=list, description="History of generated audio takes.")
    image_takes: list[TakeRecord] = Field(default_factory=list, description="History of generated image takes.")

    def get_active_audio_take(self) -> TakeRecord | None:
        if not self.active_audio_take:
            return None
        for take in self.audio_takes:
            if take.take_id == self.active_audio_take:
                return take
        return None

    def get_active_image_take(self) -> TakeRecord | None:
        if not self.active_image_take:
            return None
        for take in self.image_takes:
            if take.take_id == self.active_image_take:
                return take
        return None

    def upsert_audio_take(self, take: TakeRecord) -> None:
        if not any(existing.take_id == take.take_id for existing in self.audio_takes):
            self.audio_takes.append(take)
        self.active_audio_take = take.take_id

    def upsert_image_take(self, take: TakeRecord) -> None:
        if not any(existing.take_id == take.take_id for existing in self.image_takes):
            self.image_takes.append(take)
        self.active_image_take = take.take_id


class ResearchBrief(BaseModel):
    """Structured research notes (`research/brief.yaml`)."""

    model_config = ConfigDict(extra="forbid")

    topic: str = Field(description="Research topic.")
    summary: str = Field(description="Concise summary of the topic.")
    key_points: list[str] = Field(default_factory=list, description="Key points supporting the narrative.")
    sources: list[str] = Field(default_factory=list, description="Optional reference URLs or citations.")


class ProjectManifest(BaseModel):
    """Top-level project manifest (`openframe.yaml`)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="0.1", description="OpenFrame manifest schema version.")
    name: str = Field(description="Human-readable project title.")
    slug: str = Field(description="Filesystem-safe project slug used for export filenames.")
    topic: str = Field(default="", description="High-level topic or prompt used for research/script stages.")
    default_profile: str = Field(default="local-mock", description="Default execution profile name.")
    fps: int = Field(default=24, ge=1, le=120, description="Frames per second for timeline and rendered output.")
    resolution: Resolution = Field(default_factory=Resolution, description="Target render resolution.")
    style: StyleConfig = Field(default_factory=StyleConfig, description="Shared visual/audio/caption defaults.")
