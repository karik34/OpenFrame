"""Compiles scenes, active media takes, and word timings into Canonical Timeline IR."""

from __future__ import annotations

from openframe.schemas.project import ProjectManifest, SceneSpec
from openframe.schemas.timeline import AudioClip, CaptionCue, TimelineIR, VideoClip, WordTiming


def group_words_into_captions(
    words: list[WordTiming],
    offset_sec: float,
    max_words: int = 7,
    max_chars: int = 48,
    start_index: int = 1,
) -> list[CaptionCue]:
    """Group aligned word timings into readable subtitle cues anchored at `offset_sec`."""
    if not words:
        return []

    cues: list[CaptionCue] = []
    bucket: list[WordTiming] = []
    cue_idx = start_index

    def flush() -> None:
        nonlocal cue_idx, bucket
        if not bucket:
            return
        text = " ".join(item.word for item in bucket)
        start = round(offset_sec + bucket[0].start_sec, 3)
        end = round(offset_sec + max(bucket[0].start_sec + 0.1, bucket[-1].end_sec), 3)
        cues.append(CaptionCue(index=cue_idx, start_sec=start, end_sec=end, text=text))
        cue_idx += 1
        bucket = []

    for word_timing in words:
        projected_text = " ".join([*(w.word for w in bucket), word_timing.word])
        if bucket and (len(bucket) >= max_words or len(projected_text) > max_chars):
            flush()
        bucket.append(word_timing)
        if word_timing.word.endswith((".", "!", "?")):
            flush()

    flush()
    return cues


def build_timeline(
    manifest: ProjectManifest,
    scenes: list[SceneSpec],
    alignments: dict[str, list[WordTiming]],
    audio_durations: dict[str, float],
) -> TimelineIR:
    """Build a sequential renderer-agnostic `TimelineIR` from scenes and aligned audio."""
    video_track: list[VideoClip] = []
    narration_track: list[AudioClip] = []
    captions: list[CaptionCue] = []

    cursor_sec = 0.0
    next_cue_index = 1

    for scene in scenes:
        audio_take = scene.get_active_audio_take()
        image_take = scene.get_active_image_take()
        if audio_take is None:
            raise ValueError(f"Scene '{scene.id}' has no active audio take.")
        if image_take is None:
            raise ValueError(f"Scene '{scene.id}' has no active image take.")

        audio_dur = audio_durations[scene.id]
        clip_dur = round(audio_dur + scene.padding_sec, 3)

        video_track.append(
            VideoClip(
                id=f"video:{scene.id}",
                scene_id=scene.id,
                asset_path=image_take.asset_path,
                start_sec=round(cursor_sec, 3),
                duration_sec=clip_dur,
                motion=scene.motion,
                transition=scene.transition,
            )
        )
        narration_track.append(
            AudioClip(
                id=f"audio:{scene.id}",
                scene_id=scene.id,
                asset_path=audio_take.asset_path,
                start_sec=round(cursor_sec, 3),
                duration_sec=round(audio_dur, 3),
            )
        )

        scene_words = alignments.get(scene.id, [])
        scene_cues = group_words_into_captions(
            scene_words,
            offset_sec=cursor_sec,
            start_index=next_cue_index,
        )
        captions.extend(scene_cues)
        next_cue_index += len(scene_cues)
        cursor_sec = round(cursor_sec + clip_dur, 3)

    return TimelineIR(
        project_slug=manifest.slug,
        fps=manifest.fps,
        resolution=manifest.resolution,
        total_duration_sec=round(cursor_sec, 3),
        burn_captions=manifest.style.burn_captions,
        video_track=video_track,
        narration_track=narration_track,
        captions=captions,
    )
