# OpenFrame

**Open-source, provider- and renderer-agnostic AI video production engine and studio.**

OpenFrame is a long-term, community-developed system for turning research, scripts, narration, visual generation, motion, and editing into reproducible video outputs — without proprietary databases or vendor lock-in.

Everything in a project lives in plain, Git-friendly files (`YAML`, `JSON`, `Markdown`) paired with generated media assets and a deterministic lockfile (`openframe.lock.json`). Swap local self-hosted models (`Ollama`, `Kokoro`, `Whisper`, `ComfyUI`) and cloud APIs per environment via profiles without rewriting your project.

---

## Core Principles

- **Files over databases:** Every project is a self-contained directory that can be diffed, versioned in Git, shared, and archived.
- **One engine, multiple surfaces:** The `openframe` CLI (Milestone 1) and the upcoming local React/TypeScript Web Studio (Milestone 2) run on the same Python core engine.
- **Capability interfaces, not vendor SDKs:** Stages talk to abstract contracts (`TextProvider`, `SpeechProvider`, `AlignmentProvider`, `ImageProvider`, `VideoProvider`, `Renderer`), never a specific provider SDK.
- **Reproducible, incremental builds:** A content-addressed DAG cache (`openframe.lock.json`) skips unchanged scenes and rebuilds only what was edited.
- **Non-destructive multi-take workflow:** Generating new audio or image takes preserves prior takes and switches the active pointer in the scene file.
- **Open interchange:** OpenFrame targets FFmpeg as the baseline local renderer and plans OpenTimelineIO (`.otio`) export so creators can finish edits in Kdenlive, Blender VSE, or DaVinci Resolve.

---

## Architecture Overview

```text
  openframe CLI (Headless)          Local Web Studio UI (Milestone 2)
             \                                    /
              v                                  v
  +----------------------------------------------------------------+
  |                     OpenFrame Core Engine                      |
  |  • Pydantic schemas & JSON Schema export (`openframe schema`)  |
  |  • DAG pipeline runner & provenance lock (`openframe.lock.json`)|
  |  • Canonical Timeline IR (`timeline.json`)                     |
  +------------------------------+---------------------------------+
                                 |
              +------------------+------------------+
              v                                     v
  +--------------------------+       +-----------------------------+
  | Provider Adapter Registry|       | Renderer & Export Registry  |
  | • mock / procedural      |       | • FFmpeg (baseline local)   |
  | • OpenAI-compat LLM/TTS  |       | • HTML/SVG overlays (M3)    |
  | • Whisper alignment      |       | • OpenTimelineIO export (M3)|
  | • ComfyUI JSON workflows |       +-----------------------------+
  | • Third-party plugins    |
  +--------------------------+
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design and [docs/adr/](docs/adr/) for recorded architectural decisions.

---

## Quickstart

### Prerequisites

- **Python 3.12+**
- **FFmpeg & ffprobe** (for video/audio assembly and subtitle rendering)
  - Ubuntu/Debian: `sudo apt-get install ffmpeg fonts-dejavu-core`
  - macOS: `brew install ffmpeg`

### Install

Using [`uv`](https://docs.astral.sh/uv/) (recommended):

```bash
uv venv .venv
uv pip install -e ".[dev]"
source .venv/bin/activate
```

Or with standard `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Run Your First Video (100% Offline, No GPU Required)

```bash
# 1. Create a starter project directory
openframe init my-video --title "Hello OpenFrame"

# 2. Validate manifests, profiles, and scene files
openframe validate my-video

# 3. Inspect available built-in provider and renderer adapters
openframe providers

# 4. Run the full DAG pipeline (research → script → narration → visuals → timeline → render)
openframe build my-video

# 5. Inspect cache status (all nodes should report CLEAN)
openframe status my-video
```

Your rendered video and captions will be written to:

- `my-video/exports/hello-openframe.mp4`
- `my-video/exports/hello-openframe.srt`

Re-running `openframe build my-video` completes instantaneously using the cache. Edit a single scene's `visual_prompt` in `my-video/scenes/02-modular-workflow.yaml` and re-run `openframe build my-video` to watch only that scene's visuals, `timeline.json`, and the final render rebuild.

### Useful Commands

| Command | Purpose |
| :--- | :--- |
| `openframe init <dir>` | Scaffold a new project with profiles and starter scenes (`--empty-scenes` to generate from topic) |
| `openframe validate <dir>` | Validate `openframe.yaml`, `profiles.yaml`, and all `scenes/*.yaml` files |
| `openframe status <dir>` | Show which DAG nodes are `CLEAN` (cached) or `DIRTY` (and why) |
| `openframe build <dir>` | Execute pipeline up to `--stage` (`research`, `script`, `narration`, `visuals`, `timeline`, `render`) |
| `openframe render <dir>` | Build timeline if needed and render video via the active renderer |
| `openframe providers` | List registered AI providers and renderers |
| `openframe serve [dir]` | Start the local FastAPI API server and built Web Studio UI (`http://127.0.0.1:8420`) |
| `openframe schema` | Export Pydantic JSON Schemas for editor validation and the Web Studio (`studio/src/schemas`) |

### Launch the Local Web Studio (Milestone 2)

```bash
# Build the React/TypeScript frontend (requires Node.js 22+ and pnpm)
pnpm --dir studio install
pnpm --dir studio run build

# Serve both the API/SSE backend and the Web Studio UI from one command
openframe serve ./projects --port 8420
```

For frontend development with hot reload, run `openframe serve ./projects --port 8420` in one terminal and `pnpm --dir studio run dev` in another (Vite proxies `/api` to `http://127.0.0.1:8420`).

---

## Execution Profiles (Local, Self-Hosted, or Hybrid)

Each generated project ships with three ready-to-edit profiles in `profiles.yaml`:

1. **`local-mock` (default):** Zero-GPU, 100% offline deterministic workflow (`mock-text`, `tone-speech`, `deterministic-align`, `procedural-image`, `ffmpeg`). Ideal for trying OpenFrame, developing plugins, and running CI tests.
2. **`local-self-hosted`:** Connects to local self-hosted services on loopback:
   - LLM: `Ollama` (`http://127.0.0.1:11434/v1`)
   - TTS: OpenAI-compatible speech server such as `Kokoro-FastAPI` (`http://127.0.0.1:8880/v1`) or offline `espeak`
   - Alignment: Self-hosted Whisper endpoint (`http://127.0.0.1:8000/v1`) or `deterministic-align`
   - Images: `ComfyUI` (`http://127.0.0.1:8188`) driven by a declarative workflow pack (`workflows/comfyui/sdxl-keyframe/`)
3. **`openai-compatible`:** Demonstrates calling remote OpenAI-compatible endpoints using `api_key_env: OPENAI_API_KEY` — secrets are never stored in project files.

---

## Documentation & Community

- [ARCHITECTURE.md](ARCHITECTURE.md) — System layers, project schema, DAG caching, adapter contracts, and Timeline IR
- [ROADMAP.md](ROADMAP.md) — Phased milestones from CLI MVP to Web Studio and community plugin ecosystem
- [CONTRIBUTING.md](CONTRIBUTING.md) — Onboarding paths for both **software developers** and **AI media creators**
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — Community standards
- [docs/adr/](docs/adr/) — Architecture Decision Records explaining *why* decisions were made
- [studio/README.md](studio/README.md) — Milestone 2 React/TypeScript Web Studio boundary and schema sync
- [workflows/comfyui/sdxl-keyframe/](workflows/comfyui/sdxl-keyframe/) — Example declarative ComfyUI workflow pack

---

## License

OpenFrame is licensed under the **[Apache License 2.0](LICENSE)**.

In plain English: anyone can freely use, modify, self-host, share, and build plugins or commercial projects on top of OpenFrame, as long as they keep the license notice and state what they changed — and contributors also grant an explicit patent license for their contributions. See [ADR-0004](docs/adr/0004-apache-2-open-source-license.md) for why Apache 2.0 was selected.
