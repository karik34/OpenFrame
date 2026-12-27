# OpenFrame Architecture

This document defines the modular architecture of **OpenFrame** — an open-source, provider- and renderer-agnostic AI video production engine designed for long-term community development and reproducible local workflows.

---

## 1. Architectural Layers

1. **Execution Surfaces**
   - **Headless CLI (`openframe`)** — Implemented in Milestone 1 using Typer and Rich for scripted, reproducible local and CI video builds.
   - **Local Web Studio UI (`studio/`)** — Planned for Milestone 2 (TypeScript + React + Vite). Communicates with the same Python core engine over a local HTTP/WebSocket API using JSON Schemas exported by `openframe schema`.

2. **Core Engine (`src/openframe/`)**
   - **Schemas (`schemas/`)** — Strict Pydantic v2 models for project manifests, execution profiles, scenes, research briefs, canonical timelines, and lockfiles.
   - **Project I/O (`project_io.py`)** — Reads and writes the Git-friendly project directory layout deterministically.
   - **DAG Pipeline Runner (`engine/pipeline.py`)** — Runs stages in dependency order (`research` → `script` → `narration` → `visuals` → `timeline` → `render`), computes canonical SHA-256 cache keys, skips unchanged nodes, and persists `openframe.lock.json`.
   - **Timeline Builder (`engine/timeline_builder.py`)** — Compiles scene specs, active media takes, audio durations, and word-level alignments into the renderer-agnostic `TimelineIR`.

3. **AI Provider Adapter Registry (`src/openframe/providers/`)**
   - Capability-based abstract base classes:
     - `TextProvider` — Research brief and scene breakdown generation.
     - `SpeechProvider` — Text-to-speech synthesis returning audio and duration.
     - `AlignmentProvider` — Word-level timestamp alignment for captions and pacing.
     - `ImageProvider` — Keyframe/storyboard generation with seed and dimension control.
     - `VideoProvider` — Interface reserved for Milestone 3 image-to-video animation adapters.
   - Providers are resolved from `ProviderRegistry` by built-in name, Python entry points (`openframe.providers` group), or explicit `"package.module:ClassName"` import paths in `profiles.yaml`.

4. **Renderer & Export Registry (`src/openframe/renderers/`)**
   - `Renderer` consumes a `TimelineIR` plus the project root and produces output artifacts in `exports/`.
   - Baseline local renderer: `FFmpegRenderer` (`ffmpeg`) supporting cuts, Ken Burns motion presets (`static`, `zoom_in`, `zoom_out`, `pan_left`, `pan_right`), audio-locked segments, `.srt` generation, and burned-in (or soft-muxed) captions.
   - Future Milestone 3 renderers/exporters plug into the same `TimelineIR`: HTML/SVG motion overlays and OpenTimelineIO (`.otio`) interchange.

---

## 2. Project Directory Specification

Every OpenFrame project is a self-contained directory:

```text
my-project/
├── openframe.yaml          # Creative manifest: name, slug, fps, resolution, style defaults
├── profiles.yaml           # Execution bindings: maps capabilities to local/remote providers
├── research/
│   └── brief.yaml          # Structured topic summary, key points, and source references
├── script/
│   └── narrative.md        # Human-readable master script
├── scenes/
│   ├── 01-intro.yaml       # Narration, visual prompt, seed, motion, transition, take history
│   ├── 02-main.yaml
│   └── 03-outro.yaml
├── assets/
│   ├── audio/              # Generated audio takes (*.wav) and word alignments (*.align.json)
│   └── images/             # Generated keyframe takes (*.png)
├── timeline.json           # Compiled Canonical Timeline IR
├── openframe.lock.json     # Provenance lockfile: cache keys, providers, and asset SHA-256 hashes
└── exports/
    ├── my-project.mp4      # Final rendered video
    └── my-project.srt      # SubRip caption sidecar
```

### Secrets Handling

`profiles.yaml` is safe to commit to Git because it never stores API keys or credentials. Remote adapters reference environment variable names via `api_key_env` (for example `api_key_env: OPENAI_API_KEY`), resolved strictly at runtime.

---

## 3. Reproducible DAG Execution & Incremental Caching

The pipeline executes six logical stages:

```text
research  -->  script  -->  narration:{scene_id}  --+
                       |                            |--> timeline --> render
                       +--> visuals:{scene_id}   ---+
```

Each node records an entry in `openframe.lock.json`:

- `node_id`: Unique node identifier (e.g. `narration:01-intro`, `visuals:02-main`, `timeline`, `render`).
- `cache_key`: SHA-256 digest of canonical JSON combining the node's semantic inputs and each participating adapter's `config_fingerprint()`.
- `provider`: Identifier of the adapter that produced the output.
- `outputs`: Map of project-relative POSIX asset paths to streaming SHA-256 digests of the output files on disk.

A node is considered **CLEAN** (cached) only if:
1. A matching `node_id` exists in `openframe.lock.json`,
2. Its recorded `cache_key` matches the freshly computed `cache_key`, and
3. Every file listed in `outputs` still exists on disk and matches its recorded SHA-256 hash.

### Non-Destructive Takes

When `narration:{scene_id}` or `visuals:{scene_id}` runs, OpenFrame writes output files named with the short cache key hash (`{scene_id}_{cache_key[:8]}.wav` / `.png`), appends a `TakeRecord` to the scene YAML (deduplicated by `take_id`), and updates `active_audio_take` / `active_image_take`. Earlier takes remain intact on disk for comparison or rollback.

---

## 4. Declarative ComfyUI Workflow Packs

To let AI media creators extend OpenFrame without writing Python engine code, `ComfyUIImageProvider` loads self-contained workflow directories containing:

- `workflow_api.json` — Standard ComfyUI API-format graph export.
- `adapter.yaml` — Maps logical OpenFrame inputs (`prompt`, `negative_prompt`, `seed`, `width`, `height`) to `(node_id, input_key)` targets in the workflow graph, plus `output_node_id`.

`ComfyUIImageProvider.config_fingerprint()` hashes both `adapter.yaml` and `workflow_api.json`, so editing a workflow node or sampler setting automatically invalidates only the affected visual nodes and downstream timeline/render stages.

See [workflows/comfyui/sdxl-keyframe/](workflows/comfyui/sdxl-keyframe/) for the reference pack.

---

## 5. Canonical Timeline IR (`timeline.json`)

`TimelineIR` decouples creative assembly from any single renderer:

- **Tracks:** `video_track` (ordered `VideoClip` items with `motion` and `transition` metadata) and `narration_track` (aligned `AudioClip` items with `gain_db`).
- **Captions:** `captions` (`CaptionCue` entries grouped from word-level timings, shifted by each scene's timeline start offset).
- **Render Parameters:** `fps`, `resolution` (validated positive even integers for `yuv420p` compatibility), `total_duration_sec`, and `burn_captions`.

In Milestone 2 and 3, the Web Studio timeline editor will read and manipulate `TimelineIR`, and exporters (such as OpenTimelineIO) will translate `TimelineIR` directly to NLE formats without re-running AI generation.
