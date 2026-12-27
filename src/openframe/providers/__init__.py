"""Provider adapter package exports."""

from openframe.providers.base import (
    AlignmentProvider,
    ImageProvider,
    ImageRequest,
    ImageResult,
    ProviderDescriptor,
    SpeechProvider,
    SpeechResult,
    TextProvider,
    VideoProvider,
)
from openframe.providers.registry import ProviderRegistry

__all__ = [
    "AlignmentProvider",
    "ImageProvider",
    "ImageRequest",
    "ImageResult",
    "ProviderDescriptor",
    "ProviderRegistry",
    "SpeechProvider",
    "SpeechResult",
    "TextProvider",
    "VideoProvider",
]
