"""Execution profile schemas binding abstract capabilities to concrete adapters."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProviderBinding(BaseModel):
    """Binding from a pipeline capability to a provider/renderer adapter.

    Never store secrets in `options`; reference environment variables via `api_key_env`.
    """

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(
        description="Registered adapter name or dynamic 'package.module:ClassName' import path."
    )
    options: dict[str, Any] = Field(
        default_factory=dict,
        description="Adapter-specific non-secret configuration options.",
    )


class ExecutionProfile(BaseModel):
    """Named mapping from capabilities to provider and renderer bindings."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(default="", description="Human-readable explanation of this profile.")
    text: ProviderBinding = Field(description="Text/LLM capability binding for research and scripting.")
    speech: ProviderBinding = Field(description="Speech synthesis (TTS) capability binding.")
    alignment: ProviderBinding = Field(description="Audio-to-text word alignment capability binding.")
    image: ProviderBinding = Field(description="Keyframe image generation capability binding.")
    video: ProviderBinding | None = Field(
        default=None,
        description="Optional image-to-video animation binding (Milestone 3).",
    )
    renderer: ProviderBinding = Field(
        default_factory=lambda: ProviderBinding(provider="ffmpeg"),
        description="Final timeline renderer binding.",
    )


class ProfilesConfig(BaseModel):
    """Top-level `profiles.yaml` document."""

    model_config = ConfigDict(extra="forbid")

    profiles: dict[str, ExecutionProfile] = Field(
        default_factory=dict,
        description="Named execution profiles available for this project.",
    )
