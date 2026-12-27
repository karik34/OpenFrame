# OpenFrame Roadmap

OpenFrame is developed in clear, incremental milestones so every stage remains usable, documented, and community-extensible.

---

## Milestone 0 — Open-Source Foundation & Documentation
- [x] Expanded `README.md`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `ROADMAP.md`
- [x] Open-source licensing under Apache License 2.0 (`LICENSE`)
- [x] Initial Architecture Decision Records (`docs/adr/0001`–`0004`)
- [x] Reference declarative ComfyUI workflow pack (`workflows/comfyui/sdxl-keyframe/`)
- [x] Milestone 2 Web Studio boundary & schema sync note (`studio/README.md`)

## Milestone 1 — Reproducible Core Engine & Headless CLI MVP
- [x] Pydantic v2 schemas (`openframe.yaml`, `profiles.yaml`, `scenes/*.yaml`, `timeline.json`, `openframe.lock.json`)
- [x] JSON Schema export command (`openframe schema`)
- [x] Deterministic DAG runner with SHA-256 content-addressed caching and non-destructive multi-take records
- [x] Zero-GPU offline `local-mock` profile (`mock-text`, `tone-speech`, `deterministic-align`, `procedural-image`)
- [x] Optional offline `espeak` speech adapter
- [x] OpenAI-compatible HTTP adapters (`openai-compat-text`, `openai-compat-speech`) for `Ollama`, `vLLM`, `Kokoro-FastAPI`, and cloud APIs
- [x] Whisper-compatible word alignment adapter (`whisper-compat-align`)
- [x] Declarative ComfyUI image adapter (`comfyui-image`) with workflow graph hashing
- [x] `FFmpegRenderer` (`ffmpeg`) supporting Ken Burns motion presets, audio-locked segments, `.srt` generation, and burned/soft captions
- [x] Dynamic plugin loading via entry points (`openframe.providers`) and `module:ClassName` bindings
- [x] Full `openframe` CLI (`init`, `validate`, `status`, `build`, `render`, `providers`, `schema`) and automated test suite

## Milestone 2 — Local Web Studio MVP (`studio/`)
- [x] FastAPI local server wrapping `ProjectWorkspace` and `PipelineRunner` with SSE live progress (`openframe serve`)
- [x] TypeScript + React (Vite) Studio UI driven by generated JSON Schemas (`studio/src/schemas/`)
- [x] Project browser, creation modal, research/script/manifest editor, and scene storyboard cards
- [x] Multi-take generation, side-by-side comparison modal, and active-take switching
- [x] Audio-synced live timeline preview, rendered MP4 player with WebVTT captions, and live render queue

## Milestone 3 — Animation, Motion Overlays & NLE Interchange
- [ ] Concrete `VideoProvider` adapters (local ComfyUI image-to-video graphs such as Wan/LTX/SVD + optional cloud plugins)
- [ ] Declarative HTML/CSS/SVG motion-graphics overlay renderer (titles, lower thirds, kinetic captions)
- [ ] OpenTimelineIO (`.otio`) exporter for seamless handoff to Kdenlive, Blender VSE, and DaVinci Resolve
- [ ] Crossfade transitions and multi-track music/SFX mixing with automatic voice ducking

## Milestone 4 — Community Plugin & Template Ecosystem
- [ ] Community catalog & installer for declarative ComfyUI workflow packs and overlay themes
- [ ] Reusable character/style reference packs for visual continuity across scenes
- [ ] `docker compose` profiles for one-command self-hosted Studio + local AI model stacks
