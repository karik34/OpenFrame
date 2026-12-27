"""OpenAI-compatible HTTP adapters supporting Ollama, vLLM, Kokoro-FastAPI, and cloud APIs."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import httpx

from openframe.project_io import render_narrative_markdown
from openframe.providers.base import SpeechProvider, SpeechResult, TextProvider
from openframe.providers.mock import probe_audio_duration
from openframe.schemas.project import ResearchBrief, SceneSpec


def _resolve_headers(api_key_env: str | None) -> dict[str, str]:
    if not api_key_env:
        return {}
    token = os.environ.get(api_key_env, "").strip()
    if not token:
        raise RuntimeError(
            f"Environment variable '{api_key_env}' is required for this OpenAI-compatible provider "
            "but is not set."
        )
    return {"Authorization": f"Bearer {token}"}


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from an LLM response, stripping optional markdown code fences."""
    text = raw_text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"Expected a JSON object in LLM response, got: {raw_text[:200]!r}")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object, got {type(data).__name__}.")
    return data


class OpenAICompatTextProvider(TextProvider):
    """Calls any `/v1/chat/completions` endpoint (Ollama, vLLM, llama.cpp, OpenRouter, OpenAI)."""

    def __init__(
        self,
        options: dict[str, Any] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        opts = options or {}
        self.base_url = str(opts.get("base_url", "http://127.0.0.1:11434/v1")).rstrip("/")
        self.model = str(opts.get("model", "llama3.2"))
        self.api_key_env: str | None = opts.get("api_key_env")
        self.temperature = float(opts.get("temperature", 0.3))
        self.timeout_sec = float(opts.get("timeout_sec", 120.0))
        self._client = client

    def config_fingerprint(self) -> dict[str, Any]:
        # Intentionally excludes secret token values; records only non-secret config.
        return {
            "provider": "openai-compat-text",
            "base_url": self.base_url,
            "model": self.model,
            "temperature": self.temperature,
        }

    def _chat_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        headers = {"Content-Type": "application/json", **_resolve_headers(self.api_key_env)}
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        url = f"{self.base_url}/chat/completions"
        if self._client is not None:
            response = self._client.post(url, json=payload, headers=headers, timeout=self.timeout_sec)
        else:
            with httpx.Client(timeout=self.timeout_sec) as client:
                response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        body = response.json()
        content = body["choices"][0]["message"]["content"]
        return extract_json_object(content)

    def generate_research(self, topic: str) -> ResearchBrief:
        data = self._chat_json(
            system_prompt=(
                "You are a concise research producer. Reply strictly with a JSON object "
                "matching keys: topic (str), summary (str), key_points (list[str]), sources (list[str])."
            ),
            user_prompt=f"Create a structured research brief for a short explainer video about: {topic}",
        )
        return ResearchBrief.model_validate(data)

    def generate_scenes(
        self,
        topic: str,
        brief: ResearchBrief,
        count: int = 3,
    ) -> tuple[str, list[SceneSpec]]:
        data = self._chat_json(
            system_prompt=(
                "You are a documentary scriptwriter. Reply strictly with a JSON object containing "
                "key 'scenes': a list of scene objects with keys id (slug like '01-intro'), title, "
                "narration, visual_prompt, seed (int), motion ('static'|'zoom_in'|'zoom_out'|'pan_left'|'pan_right')."
            ),
            user_prompt=(
                f"Write exactly {count} concise scenes for a video about '{topic}'.\n"
                f"Summary: {brief.summary}\n"
                f"Key points: {json.dumps(brief.key_points)}"
            ),
        )
        raw_scenes = data.get("scenes", [])
        if not isinstance(raw_scenes, list) or not raw_scenes:
            raise ValueError("LLM response did not contain a non-empty 'scenes' list.")
        scenes = [SceneSpec.model_validate(item) for item in raw_scenes]
        return render_narrative_markdown(topic, scenes), scenes


class OpenAICompatSpeechProvider(SpeechProvider):
    """Calls any `/v1/audio/speech` endpoint (Kokoro-FastAPI, OpenedAI-Speech, LocalAI, OpenAI)."""

    def __init__(
        self,
        options: dict[str, Any] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        opts = options or {}
        self.base_url = str(opts.get("base_url", "http://127.0.0.1:8880/v1")).rstrip("/")
        self.model = str(opts.get("model", "kokoro"))
        self.default_voice = str(opts.get("voice", "af_heart"))
        self.response_format = str(opts.get("response_format", "wav"))
        self.api_key_env: str | None = opts.get("api_key_env")
        self.timeout_sec = float(opts.get("timeout_sec", 120.0))
        self._client = client

    def config_fingerprint(self) -> dict[str, Any]:
        return {
            "provider": "openai-compat-speech",
            "base_url": self.base_url,
            "model": self.model,
            "default_voice": self.default_voice,
            "response_format": self.response_format,
        }

    def synthesize(self, text: str, voice: str, output_path: Path) -> SpeechResult:
        effective_voice = self.default_voice if voice in {"", "default"} else voice
        headers = {"Content-Type": "application/json", **_resolve_headers(self.api_key_env)}
        payload = {
            "model": self.model,
            "voice": effective_voice,
            "input": text,
            "response_format": self.response_format,
        }
        url = f"{self.base_url}/audio/speech"
        if self._client is not None:
            response = self._client.post(url, json=payload, headers=headers, timeout=self.timeout_sec)
        else:
            with httpx.Client(timeout=self.timeout_sec) as client:
                response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(response.content)
        duration_sec, sample_rate = probe_audio_duration(output_path)
        return SpeechResult(
            audio_path=output_path,
            duration_sec=duration_sec,
            sample_rate=sample_rate,
            metadata={"model": self.model, "voice": effective_voice},
        )
