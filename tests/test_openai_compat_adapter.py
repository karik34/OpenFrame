"""Tests for OpenAI-compatible LLM, speech, and Whisper alignment HTTP adapters."""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path

import httpx

from openframe.providers.openai_compat import (
    OpenAICompatSpeechProvider,
    OpenAICompatTextProvider,
    extract_json_object,
)
from openframe.providers.whisper_align import WhisperAlignmentProvider


def _make_silence_wav_bytes(duration_sec: float = 1.0, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(duration_sec * sample_rate))
    return buf.getvalue()


def test_extract_json_object_handles_markdown_fences() -> None:
    raw = 'Here you go:\n```json\n{"topic": "Solar", "summary": "Sun power", "key_points": ["A"]}\n```'
    parsed = extract_json_object(raw)
    assert parsed["topic"] == "Solar"
    assert parsed["key_points"] == ["A"]


def test_openai_compat_text_provider_research_and_scenes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        body = json.loads(request.content.decode("utf-8"))
        user_msg = body["messages"][1]["content"]
        if "research brief" in user_msg:
            content = (
                "```json\n"
                + json.dumps(
                    {
                        "topic": "Open Video",
                        "summary": "Modular open-source video production.",
                        "key_points": ["Git-friendly files", "Local models"],
                        "sources": ["https://example.org"],
                    }
                )
                + "\n```"
            )
        else:
            content = json.dumps(
                {
                    "scenes": [
                        {
                            "id": "01-start",
                            "title": "Start",
                            "narration": "Hello from Ollama.",
                            "visual_prompt": "Studio lights",
                            "seed": 11,
                            "motion": "zoom_in",
                        }
                    ]
                }
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatTextProvider(
        options={"base_url": "http://127.0.0.1:11434/v1", "model": "llama3.2"},
        client=client,
    )

    brief = provider.generate_research("Open Video")
    assert brief.topic == "Open Video"
    assert len(brief.key_points) == 2

    narrative, scenes = provider.generate_scenes("Open Video", brief, count=1)
    assert "# Open Video" in narrative
    assert len(scenes) == 1
    assert scenes[0].id == "01-start"


def test_openai_compat_speech_provider_writes_wav_and_measures_duration(tmp_path: Path) -> None:
    wav_bytes = _make_silence_wav_bytes(duration_sec=1.25, sample_rate=16000)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/audio/speech"
        payload = json.loads(request.content.decode("utf-8"))
        assert payload["model"] == "kokoro"
        assert payload["voice"] == "af_heart"
        return httpx.Response(200, content=wav_bytes, headers={"content-type": "audio/wav"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatSpeechProvider(
        options={"base_url": "http://127.0.0.1:8880/v1", "model": "kokoro", "voice": "af_heart"},
        client=client,
    )

    out_path = tmp_path / "speech.wav"
    res = provider.synthesize("Testing local TTS.", "default", out_path)
    assert out_path.is_file()
    assert res.duration_sec == 1.25
    assert res.sample_rate == 16000


def test_whisper_alignment_provider_words_and_segment_fallback(tmp_path: Path) -> None:
    audio_path = tmp_path / "clip.wav"
    audio_path.write_bytes(_make_silence_wav_bytes(duration_sec=2.0))

    # Word-level response
    def word_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/audio/transcriptions"
        return httpx.Response(
            200,
            json={
                "words": [
                    {"word": "Hello", "start": 0.0, "end": 0.6},
                    {"word": "world", "start": 0.65, "end": 1.2},
                ]
            },
        )

    word_provider = WhisperAlignmentProvider(client=httpx.Client(transport=httpx.MockTransport(word_handler)))
    words = word_provider.align(audio_path, "Hello world", 2.0)
    assert [(w.word, w.start_sec, w.end_sec) for w in words] == [
        ("Hello", 0.0, 0.6),
        ("world", 0.65, 1.2),
    ]

    # Segment-only fallback response
    def seg_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"segments": [{"text": "Open source video", "start": 0.5, "end": 2.0}]},
        )

    seg_provider = WhisperAlignmentProvider(client=httpx.Client(transport=httpx.MockTransport(seg_handler)))
    seg_words = seg_provider.align(audio_path, "Open source video", 2.0)
    assert [w.word for w in seg_words] == ["Open", "source", "video"]
    assert seg_words[0].start_sec >= 0.5
    assert seg_words[-1].end_sec <= 2.0
