"""Zero-GPU, 100% offline baseline providers (plus optional espeak-ng TTS)."""

from __future__ import annotations

import math
import random
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from openframe.project_io import render_narrative_markdown, slugify, starter_research_brief, starter_scenes
from openframe.providers.base import (
    AlignmentProvider,
    ImageProvider,
    ImageRequest,
    ImageResult,
    SpeechProvider,
    SpeechResult,
    TextProvider,
)
from openframe.schemas.project import ResearchBrief, SceneSpec
from openframe.schemas.timeline import WordTiming

_DEFAULT_SAMPLE_RATE = 24000
_FONT_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)
_FONT_REGULAR_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)


def probe_audio_duration(path: Path) -> tuple[float, int]:
    """Measure audio duration (seconds) and sample rate using stdlib `wave` with `ffprobe` fallback."""
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 3), rate
        except wave.Error:
            pass

    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise RuntimeError(
            f"Could not determine audio duration for {path}; install ffmpeg/ffprobe."
        )
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=sample_rate",
            "-of",
            "default=noprint_wrappers=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = 0.0
    sample_rate = _DEFAULT_SAMPLE_RATE
    for line in result.stdout.splitlines():
        if line.startswith("duration="):
            value = line.split("=", 1)[1].strip()
            if value and value != "N/A":
                duration = round(float(value), 3)
        elif line.startswith("sample_rate="):
            value = line.split("=", 1)[1].strip()
            if value and value != "N/A":
                sample_rate = int(value)
    if duration <= 0.0:
        raise RuntimeError(f"ffprobe returned non-positive duration for {path}")
    return duration, sample_rate


def _load_font(candidates: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) == max_lines - 1:
                break
    remaining_index = sum(len(line.split()) for line in lines)
    tail_words = words[remaining_index:]
    if tail_words:
        tail = " ".join(tail_words)
        while len(tail) > 3:
            bbox = draw.textbbox((0, 0), tail, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                break
            tail = tail[:-4].rstrip() + "..."
        lines.append(tail)
    return lines[:max_lines]


class MockTextProvider(TextProvider):
    """Deterministic offline text provider requiring no LLM or network access."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options = options or {}

    def config_fingerprint(self) -> dict[str, Any]:
        return {"provider": "mock-text", "version": "1"}

    def generate_research(self, topic: str) -> ResearchBrief:
        return starter_research_brief(topic)

    def generate_scenes(
        self,
        topic: str,
        brief: ResearchBrief,
        count: int = 3,
    ) -> tuple[str, list[SceneSpec]]:
        _, base_scenes = starter_scenes(topic)
        if count <= len(base_scenes):
            scenes = base_scenes[: max(1, count)]
        else:
            scenes = list(base_scenes)
            for idx in range(len(base_scenes) + 1, count + 1):
                point = brief.key_points[(idx - 1) % len(brief.key_points)] if brief.key_points else topic
                scenes.append(
                    SceneSpec(
                        id=f"{idx:02d}-{slugify(f'chapter-{idx}')}",
                        title=f"Chapter {idx}",
                        narration=f"Exploring {topic}: {point}",
                        visual_prompt=f"Editorial illustration depicting {point}, soft studio lighting",
                        seed=100 * idx + idx,
                    )
                )
        return render_narrative_markdown(topic, scenes), scenes


class ToneSpeechProvider(SpeechProvider):
    """Deterministic offline audio placeholder emitting gentle word-paced harmonic chimes."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = options or {}
        self.sample_rate = int(opts.get("sample_rate", _DEFAULT_SAMPLE_RATE))
        self.sec_per_word = float(opts.get("sec_per_word", 0.36))

    def config_fingerprint(self) -> dict[str, Any]:
        return {
            "provider": "tone-speech",
            "version": "1",
            "sample_rate": self.sample_rate,
            "sec_per_word": self.sec_per_word,
        }

    def synthesize(self, text: str, voice: str, output_path: Path) -> SpeechResult:
        words = [w for w in re.split(r"\s+", text.strip()) if w]
        duration = max(1.8, round(len(words) * self.sec_per_word, 2))
        total_frames = int(round(duration * self.sample_rate))

        # Pentatonic-inspired soft frequencies selected deterministically from voice & word index.
        scale = (220.0, 246.94, 293.66, 329.63, 392.0, 440.0)
        voice_offset = sum(ord(ch) for ch in voice) % len(scale)
        word_count = max(1, len(words))
        frames_per_word = total_frames / float(word_count)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        samples = bytearray()
        two_pi = 2.0 * math.pi
        for frame_idx in range(total_frames):
            word_idx = min(word_count - 1, int(frame_idx / frames_per_word))
            local_pos = (frame_idx - word_idx * frames_per_word) / max(1.0, frames_per_word)
            # Soft attack/release window with tiny silence gap between words.
            if local_pos > 0.88:
                env = 0.0
            elif local_pos < 0.12:
                env = math.sin((local_pos / 0.12) * (math.pi / 2.0))
            else:
                env = math.sin(((0.88 - local_pos) / 0.76) * (math.pi / 2.0))
            freq = scale[(word_idx + voice_offset) % len(scale)]
            t = frame_idx / float(self.sample_rate)
            # Warm fundamental + gentle octave overtone.
            wave_val = 0.72 * math.sin(two_pi * freq * t) + 0.18 * math.sin(two_pi * (freq * 2.0) * t)
            pcm = int(max(-1.0, min(1.0, wave_val * env * 0.22)) * 32767)
            samples.extend(struct.pack("<h", pcm))

        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(bytes(samples))

        return SpeechResult(
            audio_path=output_path,
            duration_sec=round(total_frames / float(self.sample_rate), 3),
            sample_rate=self.sample_rate,
            metadata={"voice": voice, "word_count": len(words), "synthetic_tone": True},
        )


class EspeakSpeechProvider(SpeechProvider):
    """Optional offline TTS invoking local `espeak-ng` binary."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = options or {}
        self.speed_wpm = int(opts.get("speed_wpm", 160))

    def config_fingerprint(self) -> dict[str, Any]:
        return {"provider": "espeak", "speed_wpm": self.speed_wpm}

    def synthesize(self, text: str, voice: str, output_path: Path) -> SpeechResult:
        binary = shutil.which("espeak-ng") or shutil.which("espeak")
        if binary is None:
            raise RuntimeError(
                "espeak-ng is not installed. Install it via `sudo apt-get install espeak-ng` "
                "(or switch your profile speech provider to 'tone-speech' or 'openai-compat-speech')."
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [binary, "-s", str(self.speed_wpm), "-w", str(output_path)]
        if voice and voice != "default":
            cmd.extend(["-v", voice])
        cmd.append(text)
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        duration_sec, sample_rate = probe_audio_duration(output_path)
        return SpeechResult(
            audio_path=output_path,
            duration_sec=duration_sec,
            sample_rate=sample_rate,
            metadata={"voice": voice, "binary": Path(binary).name},
        )


class DeterministicAlignmentProvider(AlignmentProvider):
    """Character- and punctuation-weighted word alignment requiring no ASR model."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options = options or {}

    def config_fingerprint(self) -> dict[str, Any]:
        return {"provider": "deterministic-align", "version": "1"}

    def align(self, audio_path: Path, transcript: str, duration_sec: float) -> list[WordTiming]:
        del audio_path  # Unused by deterministic estimator.
        words = [w for w in re.split(r"\s+", transcript.strip()) if w]
        if not words or duration_sec <= 0.0:
            return []

        weights: list[float] = []
        for word in words:
            base = max(1.0, float(len(re.sub(r"[^A-Za-z0-9]", "", word))))
            if word.endswith((".", "!", "?")):
                base += 2.5
            elif word.endswith((",", ";", ":")):
                base += 1.2
            weights.append(base)

        total_weight = sum(weights)
        timings: list[WordTiming] = []
        cursor = 0.0
        for idx, (word, weight) in enumerate(zip(words, weights, strict=True)):
            span = duration_sec * (weight / total_weight)
            end = duration_sec if idx == len(words) - 1 else min(duration_sec, cursor + span)
            timings.append(
                WordTiming(
                    word=word,
                    start_sec=round(cursor, 3),
                    end_sec=round(max(cursor, end), 3),
                )
            )
            cursor = end
        return timings


class ProceduralImageProvider(ImageProvider):
    """Deterministic Pillow storyboard card renderer for offline zero-GPU pipelines."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options = options or {}

    def config_fingerprint(self) -> dict[str, Any]:
        return {"provider": "procedural-image", "version": "1"}

    def generate(self, request: ImageRequest, output_path: Path) -> ImageResult:
        rng = random.Random(request.seed)
        w, h = request.width, request.height

        # Seeded dark-editorial color pairs for pleasing contrast.
        palettes = (
            ((16, 28, 48), (28, 86, 102), (242, 180, 92)),
            ((24, 24, 42), (76, 54, 110), (118, 206, 198)),
            ((22, 34, 38), (44, 92, 78), (244, 154, 108)),
            ((34, 22, 36), (112, 54, 72), (245, 206, 128)),
        )
        c_top, c_bot, accent = palettes[rng.randrange(len(palettes))]
        shift = rng.randint(-10, 10)
        c_top = tuple(max(0, min(255, c + shift)) for c in c_top)

        # Render vertical gradient quickly via a 1xH column resized to WxH.
        col = Image.new("RGB", (1, h))
        for y in range(h):
            t = y / max(1, h - 1)
            r = int(c_top[0] * (1 - t) + c_bot[0] * t)
            g = int(c_top[1] * (1 - t) + c_bot[1] * t)
            b = int(c_top[2] * (1 - t) + c_bot[2] * t)
            col.putpixel((0, y), (r, g, b))
        img = col.resize((w, h), resample=Image.Resampling.BILINEAR)
        draw = ImageDraw.Draw(img, "RGBA")

        # Subtle geometric framing grid and seeded decorative circles.
        step = max(24, min(w, h) // 10)
        for gx in range(step, w, step):
            draw.line([(gx, 0), (gx, h)], fill=(255, 255, 255, 14), width=1)
        for gy in range(step, h, step):
            draw.line([(0, gy), (w, gy)], fill=(255, 255, 255, 14), width=1)

        for _ in range(3):
            radius = rng.randint(max(20, min(w, h) // 8), max(40, min(w, h) // 3))
            cx = rng.randint(0, w)
            cy = rng.randint(0, h)
            draw.ellipse(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                fill=(*accent, 22),
                outline=(*accent, 55),
                width=2,
            )

        margin = max(18, int(w * 0.06))
        draw.rectangle(
            [margin // 2, margin // 2, w - margin // 2, h - margin // 2],
            outline=(255, 255, 255, 45),
            width=max(1, min(w, h) // 360),
        )

        # Typography scales cleanly from thumbnail sizes (320x180) up to 1080p/4K.
        title_size = max(16, int(h * 0.085))
        body_size = max(11, int(h * 0.042))
        badge_size = max(10, int(h * 0.032))

        title_font = _load_font(_FONT_BOLD_CANDIDATES, title_size)
        body_font = _load_font(_FONT_REGULAR_CANDIDATES, body_size)
        badge_font = _load_font(_FONT_BOLD_CANDIDATES, badge_size)

        badge_text = f"OPENFRAME  |  SEED {request.seed}  |  {w}x{h}"
        draw.text((margin, margin), badge_text, fill=(*accent, 235), font=badge_font)

        # Accent rule under badge.
        rule_y = margin + int(badge_size * 1.7)
        draw.rectangle([margin, rule_y, margin + max(48, w // 8), rule_y + max(2, h // 180)], fill=(*accent, 230))

        title_text = request.scene_title or "Storyboard Scene"
        title_y = rule_y + int(h * 0.06)
        title_lines = _wrap_text(draw, title_text, title_font, max_width=w - margin * 2, max_lines=2)
        for line in title_lines:
            draw.text((margin, title_y), line, fill=(248, 250, 252, 255), font=title_font)
            title_y += int(title_size * 1.25)

        prompt_text = request.prompt
        if request.style:
            prompt_text = f"{prompt_text} ({request.style})"
        prompt_y = title_y + int(h * 0.04)
        prompt_lines = _wrap_text(draw, prompt_text, body_font, max_width=w - margin * 2, max_lines=4)
        for line in prompt_lines:
            draw.text((margin, prompt_y), line, fill=(214, 224, 236, 230), font=body_font)
            prompt_y += int(body_size * 1.38)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(output_path, format="PNG")
        return ImageResult(
            image_path=output_path,
            width=w,
            height=h,
            metadata={"seed": request.seed, "procedural": True},
        )
