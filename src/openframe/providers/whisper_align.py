"""Whisper-compatible HTTP word-level alignment adapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from openframe.providers.base import AlignmentProvider
from openframe.providers.mock import DeterministicAlignmentProvider
from openframe.providers.openai_compat import _resolve_headers
from openframe.schemas.timeline import WordTiming


class WhisperAlignmentProvider(AlignmentProvider):
    """Calls `/v1/audio/transcriptions` (faster-whisper-server, speaches, LocalAI, OpenAI)."""

    def __init__(
        self,
        options: dict[str, Any] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        opts = options or {}
        self.base_url = str(opts.get("base_url", "http://127.0.0.1:8000/v1")).rstrip("/")
        self.model = str(opts.get("model", "Systran/faster-whisper-small"))
        self.api_key_env: str | None = opts.get("api_key_env")
        self.timeout_sec = float(opts.get("timeout_sec", 120.0))
        self._client = client

    def config_fingerprint(self) -> dict[str, Any]:
        return {
            "provider": "whisper-compat-align",
            "base_url": self.base_url,
            "model": self.model,
        }

    def align(self, audio_path: Path, transcript: str, duration_sec: float) -> list[WordTiming]:
        headers = _resolve_headers(self.api_key_env)
        url = f"{self.base_url}/audio/transcriptions"
        data = {
            "model": self.model,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        with audio_path.open("rb") as audio_fh:
            files = {"file": (audio_path.name, audio_fh, "audio/wav")}
            if self._client is not None:
                response = self._client.post(
                    url,
                    data=data,
                    files=files,
                    headers=headers,
                    timeout=self.timeout_sec,
                )
            else:
                with httpx.Client(timeout=self.timeout_sec) as client:
                    response = client.post(url, data=data, files=files, headers=headers)
        response.raise_for_status()
        payload = response.json()

        raw_words = payload.get("words") or []
        if raw_words:
            timings: list[WordTiming] = []
            for item in raw_words:
                word = str(item.get("word", "")).strip()
                if not word:
                    continue
                start = max(0.0, float(item.get("start", 0.0)))
                end = max(start, float(item.get("end", start)))
                timings.append(WordTiming(word=word, start_sec=round(start, 3), end_sec=round(end, 3)))
            if timings:
                return timings

        # Graceful fallback for local servers returning segment-only timestamps.
        raw_segments = payload.get("segments") or []
        if raw_segments:
            fallback = DeterministicAlignmentProvider()
            timings = []
            for seg in raw_segments:
                seg_text = str(seg.get("text", "")).strip()
                seg_start = max(0.0, float(seg.get("start", 0.0)))
                seg_end = max(seg_start, float(seg.get("end", seg_start)))
                seg_words = fallback.align(audio_path, seg_text, max(0.05, seg_end - seg_start))
                for w in seg_words:
                    timings.append(
                        WordTiming(
                            word=w.word,
                            start_sec=round(seg_start + w.start_sec, 3),
                            end_sec=round(seg_start + w.end_sec, 3),
                        )
                    )
            if timings:
                return timings

        return DeterministicAlignmentProvider().align(audio_path, transcript, duration_sec)
