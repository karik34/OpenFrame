"""Baseline local FFmpeg renderer supporting Ken Burns motion, audio sync, and SRT captions."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from openframe.renderers.base import Renderer, RenderResult
from openframe.schemas.project import MotionPreset
from openframe.schemas.timeline import CaptionCue, TimelineIR


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_srt(captions: list[CaptionCue]) -> str:
    """Format `CaptionCue` entries as standard SubRip (`.srt`) text."""
    blocks: list[str] = []
    for cue in captions:
        start = _format_srt_timestamp(cue.start_sec)
        end = _format_srt_timestamp(max(cue.start_sec + 0.05, cue.end_sec))
        blocks.append(f"{cue.index}\n{start} --> {end}\n{cue.text}")
    return ("\n\n".join(blocks) + "\n") if blocks else ""


def _format_vtt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def format_webvtt(captions: list[CaptionCue]) -> str:
    """Format `CaptionCue` entries as standard WebVTT (`.vtt`) text."""
    blocks: list[str] = []
    for cue in captions:
        start = _format_vtt_timestamp(cue.start_sec)
        end = _format_vtt_timestamp(max(cue.start_sec + 0.05, cue.end_sec))
        blocks.append(f"{cue.index}\n{start} --> {end}\n{cue.text}")
    if not blocks:
        return "WEBVTT\n\n"
    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


def _ffmpeg_has_subtitles_filter(ffmpeg_bin: str) -> bool:
    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-filters"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return False
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "subtitles":
            return True
    return False


def build_video_filter(
    motion: MotionPreset,
    width: int,
    height: int,
    fps: int,
    frames: int,
) -> str:
    """Build deterministic FFmpeg `-vf` expression for a still clip."""
    if motion == MotionPreset.STATIC:
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"fps={fps},format=yuv420p"
        )

    denom = max(1, frames - 1)
    prescale = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2}"
    )
    if motion == MotionPreset.ZOOM_IN:
        motion_expr = (
            f"zoompan=z='1.0+0.15*(on/{denom})':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
        )
    elif motion == MotionPreset.ZOOM_OUT:
        motion_expr = (
            f"zoompan=z='1.15-0.15*(on/{denom})':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
        )
    elif motion == MotionPreset.PAN_RIGHT:
        motion_expr = (
            f"zoompan=z='1.15':"
            f"x='(iw-iw/zoom)*(on/{denom})':y='(ih-ih/zoom)/2':"
            f"d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
        )
    elif motion == MotionPreset.PAN_LEFT:
        motion_expr = (
            f"zoompan=z='1.15':"
            f"x='(iw-iw/zoom)*(1-on/{denom})':y='(ih-ih/zoom)/2':"
            f"d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
        )
    else:
        raise ValueError(f"Unsupported motion preset: {motion}")

    return f"{prescale},{motion_expr}"


class FFmpegRenderer(Renderer):
    """Deterministic zero-dependency local renderer backed by FFmpeg CLI."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = options or {}
        self.preset = str(opts.get("preset", "veryfast"))
        self.crf = int(opts.get("crf", 22))
        self.font_name = str(opts.get("font_name", "DejaVu Sans"))
        self.font_size = int(opts.get("font_size", 18))

    def config_fingerprint(self) -> dict[str, Any]:
        return {
            "renderer": "ffmpeg",
            "version": "1",
            "preset": self.preset,
            "crf": self.crf,
            "font_name": self.font_name,
            "font_size": self.font_size,
        }

    def _run_ffmpeg(self, args: list[str], cwd: Path | None = None) -> None:
        result = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg command failed (exit {result.returncode}): {' '.join(args)}\n"
                f"{result.stderr[-2000:]}"
            )

    def render(self, timeline: TimelineIR, project_root: Path, output_dir: Path) -> RenderResult:
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin is None:
            raise RuntimeError(
                "FFmpeg is required for rendering but was not found on PATH. "
                "Install it via `sudo apt-get install ffmpeg fonts-dejavu-core` (Linux) "
                "or `brew install ffmpeg` (macOS)."
            )
        if not timeline.video_track:
            raise ValueError("Cannot render an empty timeline with no video clips.")

        output_dir.mkdir(parents=True, exist_ok=True)
        video_out = (output_dir / f"{timeline.project_slug}.mp4").resolve()
        captions_out: Path | None = None
        srt_text = format_srt(timeline.captions)
        if srt_text:
            captions_out = (output_dir / f"{timeline.project_slug}.srt").resolve()
            captions_out.write_text(srt_text, encoding="utf-8")

        audio_by_scene = {clip.scene_id: clip for clip in timeline.narration_track}
        has_subtitles_filter = _ffmpeg_has_subtitles_filter(ffmpeg_bin)
        caption_mode = "none"

        with tempfile.TemporaryDirectory(prefix="openframe_render_") as tmp:
            temp_dir = Path(tmp)
            segment_names: list[str] = []

            for idx, vclip in enumerate(timeline.video_track):
                aclip = audio_by_scene.get(vclip.scene_id)
                if aclip is None:
                    raise ValueError(f"Timeline missing narration audio clip for scene '{vclip.scene_id}'.")

                image_path = (project_root / vclip.asset_path).resolve()
                audio_path = (project_root / aclip.asset_path).resolve()
                if not image_path.is_file():
                    raise FileNotFoundError(f"Video clip asset not found: {image_path}")
                if not audio_path.is_file():
                    raise FileNotFoundError(f"Audio clip asset not found: {audio_path}")

                dur = round(vclip.duration_sec, 3)
                frames = max(1, int(round(dur * timeline.fps)))
                vf = build_video_filter(
                    motion=vclip.motion,
                    width=timeline.resolution.width,
                    height=timeline.resolution.height,
                    fps=timeline.fps,
                    frames=frames,
                )

                seg_name = f"seg_{idx:03d}.mp4"
                seg_path = temp_dir / seg_name
                cmd: list[str] = [ffmpeg_bin, "-y"]
                if vclip.motion == MotionPreset.STATIC:
                    cmd.extend(["-loop", "1", "-t", f"{dur:.3f}"])
                # Never pass -loop 1 when feeding zoompan; zoompan outputs `d` frames per single input frame.
                cmd.extend(
                    [
                        "-i",
                        str(image_path),
                        "-i",
                        str(audio_path),
                        "-vf",
                        vf,
                        "-af",
                        f"apad,atrim=0:{dur:.3f}",
                        "-map",
                        "0:v:0",
                        "-map",
                        "1:a:0",
                        "-c:v",
                        "libx264",
                        "-preset",
                        self.preset,
                        "-crf",
                        str(self.crf),
                        "-pix_fmt",
                        "yuv420p",
                        "-r",
                        str(timeline.fps),
                        "-c:a",
                        "aac",
                        "-ar",
                        "44100",
                        "-ac",
                        "2",
                        "-t",
                        f"{dur:.3f}",
                        str(seg_path),
                    ]
                )
                self._run_ffmpeg(cmd)
                segment_names.append(seg_name)

            concat_list = temp_dir / "concat_list.txt"
            concat_list.write_text(
                "\n".join(f"file '{name}'" for name in segment_names) + "\n",
                encoding="utf-8",
            )
            concat_mp4 = temp_dir / "concat.mp4"
            self._run_ffmpeg(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c",
                    "copy",
                    str(concat_mp4),
                ]
            )

            if srt_text:
                # Copy SRT into temp_dir as a bare filename to avoid FFmpeg filtergraph path escaping bugs.
                (temp_dir / "captions.srt").write_text(srt_text, encoding="utf-8")
                if timeline.burn_captions and has_subtitles_filter:
                    style = (
                        f"FontName={self.font_name},"
                        f"FontSize={self.font_size},"
                        "PrimaryColour=&H00FFFFFF,"
                        "OutlineColour=&H00000000,"
                        "Outline=2,"
                        "MarginV=24"
                    )
                    self._run_ffmpeg(
                        [
                            ffmpeg_bin,
                            "-y",
                            "-i",
                            "concat.mp4",
                            "-vf",
                            f"subtitles=captions.srt:force_style='{style}'",
                            "-c:v",
                            "libx264",
                            "-preset",
                            self.preset,
                            "-crf",
                            str(self.crf),
                            "-pix_fmt",
                            "yuv420p",
                            "-c:a",
                            "copy",
                            "-movflags",
                            "+faststart",
                            str(video_out),
                        ],
                        cwd=temp_dir,
                    )
                    caption_mode = "burned"
                else:
                    self._run_ffmpeg(
                        [
                            ffmpeg_bin,
                            "-y",
                            "-i",
                            "concat.mp4",
                            "-i",
                            "captions.srt",
                            "-c:v",
                            "copy",
                            "-c:a",
                            "copy",
                            "-c:s",
                            "mov_text",
                            "-movflags",
                            "+faststart",
                            str(video_out),
                        ],
                        cwd=temp_dir,
                    )
                    caption_mode = "soft"
            else:
                shutil.copy2(concat_mp4, video_out)

        return RenderResult(
            video_path=video_out,
            captions_path=captions_out,
            duration_sec=timeline.total_duration_sec,
            metadata={
                "renderer": "ffmpeg",
                "segments": len(segment_names),
                "caption_mode": caption_mode,
            },
        )
