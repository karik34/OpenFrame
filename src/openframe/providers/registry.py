"""Central provider registry supporting built-ins, entry points, and module:ClassName plugins."""

from __future__ import annotations

import importlib
import importlib.metadata
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

from openframe.providers.base import (
    AlignmentProvider,
    ImageProvider,
    ProviderDescriptor,
    SpeechProvider,
    TextProvider,
    VideoProvider,
)
from openframe.providers.comfyui import ComfyUIImageProvider
from openframe.providers.mock import (
    DeterministicAlignmentProvider,
    EspeakSpeechProvider,
    MockTextProvider,
    ProceduralImageProvider,
    ToneSpeechProvider,
)
from openframe.providers.openai_compat import OpenAICompatSpeechProvider, OpenAICompatTextProvider
from openframe.providers.whisper_align import WhisperAlignmentProvider
from openframe.schemas.profiles import ProviderBinding

ENTRY_POINT_GROUP = "openframe.providers"


def _instantiate(factory: Callable[..., Any], options: dict[str, Any], project_root: Path | None) -> Any:
    """Instantiate an adapter class passing `project_root` only if accepted by its signature."""
    sig = inspect.signature(factory)
    if "project_root" in sig.parameters:
        return factory(options=options, project_root=project_root)
    return factory(options=options)


class ProviderRegistry:
    """Registry mapping capability + provider names to adapter factories."""

    def __init__(self) -> None:
        self._factories: dict[tuple[str, str], tuple[Callable[..., Any], str]] = {}
        self._register_builtins()
        self._load_entry_points()

    def register(
        self,
        capability: str,
        name: str,
        factory: Callable[..., Any],
        description: str,
    ) -> None:
        self._factories[(capability, name)] = (factory, description)

    def _register_builtins(self) -> None:
        self.register(
            "text",
            "mock-text",
            MockTextProvider,
            "Deterministic offline text generator requiring no LLM or network access.",
        )
        self.register(
            "text",
            "openai-compat-text",
            OpenAICompatTextProvider,
            "OpenAI-compatible /v1/chat/completions adapter (Ollama, vLLM, llama.cpp, OpenRouter, OpenAI).",
        )
        self.register(
            "speech",
            "tone-speech",
            ToneSpeechProvider,
            "Offline harmonic word-paced WAV placeholder synthesizer (zero external dependencies).",
        )
        self.register(
            "speech",
            "espeak",
            EspeakSpeechProvider,
            "Offline speech synthesis via local espeak-ng binary.",
        )
        self.register(
            "speech",
            "openai-compat-speech",
            OpenAICompatSpeechProvider,
            "OpenAI-compatible /v1/audio/speech adapter (Kokoro-FastAPI, OpenedAI-Speech, LocalAI, OpenAI).",
        )
        self.register(
            "alignment",
            "deterministic-align",
            DeterministicAlignmentProvider,
            "Character- and punctuation-weighted word timestamp estimator (offline).",
        )
        self.register(
            "alignment",
            "whisper-compat-align",
            WhisperAlignmentProvider,
            "OpenAI-compatible /v1/audio/transcriptions word aligner (faster-whisper-server, speaches, OpenAI).",
        )
        self.register(
            "image",
            "procedural-image",
            ProceduralImageProvider,
            "Deterministic Pillow storyboard card generator (offline, zero-GPU).",
        )
        self.register(
            "image",
            "comfyui-image",
            ComfyUIImageProvider,
            "Declarative ComfyUI API workflow pack image generator.",
        )

    def _load_entry_points(self) -> None:
        try:
            eps = importlib.metadata.entry_points(group=ENTRY_POINT_GROUP)
        except Exception:
            return
        for ep in eps:
            # Entry point names follow "<capability>.<provider_name>" convention if dotted.
            if "." not in ep.name:
                continue
            capability, provider_name = ep.name.split(".", 1)
            try:
                loaded = ep.load()
            except Exception:
                continue
            self.register(
                capability,
                provider_name,
                loaded,
                f"External plugin loaded from entry point '{ep.value}'.",
            )

    def list_descriptors(self) -> list[ProviderDescriptor]:
        items = [
            ProviderDescriptor(name=name, capability=capability, description=desc)
            for (capability, name), (_, desc) in sorted(self._factories.items())
        ]
        return items

    def _resolve_factory(self, capability: str, provider_name: str) -> Callable[..., Any]:
        key = (capability, provider_name)
        if key in self._factories:
            return self._factories[key][0]
        if ":" in provider_name:
            module_name, attr_name = provider_name.split(":", 1)
            module = importlib.import_module(module_name)
            return getattr(module, attr_name)
        available = sorted(name for cap, name in self._factories if cap == capability)
        raise KeyError(
            f"Unknown {capability} provider '{provider_name}'. "
            f"Available built-ins: {', '.join(available) or '(none)'} (or use 'package.module:ClassName')."
        )

    def create_text(self, binding: ProviderBinding, project_root: Path | None = None) -> TextProvider:
        factory = self._resolve_factory("text", binding.provider)
        return _instantiate(factory, binding.options, project_root)

    def create_speech(self, binding: ProviderBinding, project_root: Path | None = None) -> SpeechProvider:
        factory = self._resolve_factory("speech", binding.provider)
        return _instantiate(factory, binding.options, project_root)

    def create_alignment(
        self,
        binding: ProviderBinding,
        project_root: Path | None = None,
    ) -> AlignmentProvider:
        factory = self._resolve_factory("alignment", binding.provider)
        return _instantiate(factory, binding.options, project_root)

    def create_image(self, binding: ProviderBinding, project_root: Path | None = None) -> ImageProvider:
        factory = self._resolve_factory("image", binding.provider)
        return _instantiate(factory, binding.options, project_root)

    def create_video(self, binding: ProviderBinding, project_root: Path | None = None) -> VideoProvider:
        factory = self._resolve_factory("video", binding.provider)
        return _instantiate(factory, binding.options, project_root)
