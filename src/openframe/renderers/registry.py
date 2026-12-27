"""Registry of renderer backends supporting built-ins and dynamic module:ClassName plugins."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

from openframe.providers.base import ProviderDescriptor
from openframe.renderers.base import Renderer
from openframe.renderers.ffmpeg import FFmpegRenderer
from openframe.schemas.profiles import ProviderBinding


class RendererRegistry:
    """Maps renderer names to Renderer factory classes."""

    def __init__(self) -> None:
        self._factories: dict[str, tuple[Callable[..., Renderer], str]] = {}
        self.register(
            "ffmpeg",
            FFmpegRenderer,
            "Baseline local FFmpeg renderer with Ken Burns motion, audio sync, and SRT captions.",
        )

    def register(self, name: str, factory: Callable[..., Renderer], description: str) -> None:
        self._factories[name] = (factory, description)

    def list_descriptors(self) -> list[ProviderDescriptor]:
        return [
            ProviderDescriptor(name=name, capability="renderer", description=desc)
            for name, (_, desc) in sorted(self._factories.items())
        ]

    def create(self, binding: ProviderBinding) -> Renderer:
        if binding.provider in self._factories:
            factory = self._factories[binding.provider][0]
            return factory(options=binding.options)
        if ":" in binding.provider:
            module_name, attr_name = binding.provider.split(":", 1)
            module = importlib.import_module(module_name)
            cls: Any = getattr(module, attr_name)
            return cls(options=binding.options)
        available = ", ".join(sorted(self._factories)) or "(none)"
        raise KeyError(
            f"Unknown renderer '{binding.provider}'. Available built-ins: {available} "
            "(or use 'package.module:ClassName')."
        )
