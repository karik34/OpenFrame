# Contributing to OpenFrame

Thank you for helping build an open, modular, and vendor-agnostic AI video production workflow!

OpenFrame welcomes contributions from **two complementary communities**: software developers and AI media creators / technical artists.

---

## Path 1: AI Media Creators & Workflow Contributors (No Core Code Required)

You can directly improve OpenFrame's capabilities by contributing declarative assets:

1. **ComfyUI Workflow Packs (`workflows/comfyui/<pack-name>/`)**
   - Export your graph in ComfyUI **API Format** as `workflow_api.json`.
   - Create an `adapter.yaml` mapping OpenFrame's logical inputs (`prompt`, `negative_prompt`, `seed`, `width`, `height`) to node IDs and input keys, plus `output_node_id`.
   - Document required model checkpoints, LoRAs, VRAM expectations, and licenses in a short `README.md` inside the pack folder.
   - Start from [workflows/comfyui/sdxl-keyframe/](workflows/comfyui/sdxl-keyframe/) as a template.
2. **Documentation & Sample Projects**
   - Tutorials showing how to wire self-hosted `Ollama`, `Kokoro`, `Whisper`, or `ComfyUI` stacks.
   - Creative templates, motion presets, and subtitle style notes.

---

## Path 2: Software Developers (Core Engine, Adapters, Renderers, Studio)

### Local Development Setup

```bash
# Ensure FFmpeg is installed
ffmpeg -version
ffprobe -version

# Create virtual environment and install editable package with dev tools
uv venv .venv
uv pip install -e ".[dev]"
source .venv/bin/activate

# Run the test suite
pytest -v
```

### Adding a Provider Adapter

1. Implement the matching ABC in `src/openframe/providers/base.py` (`TextProvider`, `SpeechProvider`, `AlignmentProvider`, `ImageProvider`, or `VideoProvider`).
2. Ensure `config_fingerprint()` returns a JSON-serializable dict reflecting every setting that affects output determinism (model name, endpoint, workflow hashes — **never** include secret API key values).
3. Register the adapter in `src/openframe/providers/registry.py` (or package it separately via the `openframe.providers` Python entry point group).
4. Add unit tests using `httpx.MockTransport` or offline fixtures so CI stays fast and GPU-free.

### Adding a Renderer or Exporter

1. Subclass `Renderer` in `src/openframe/renderers/base.py`.
2. Consume `TimelineIR` cleanly without mutating project scene files.
3. Register it in `src/openframe/renderers/registry.py` and test outputs against a temporary `TimelineIR`.

### Architecture Decision Records (ADRs)

Significant design decisions (new core schema fields, plugin contracts, renderer architecture, or licensing changes) should include a short ADR in `docs/adr/` explaining context, decision, and consequences.

---

## Code Standards & Pull Requests

- Keep changes focused, readable, and well-typed (Python 3.12+, Pydantic v2 models).
- Never commit API keys, secrets, or large binary media files into Git.
- Verify `pytest -v` passes locally before opening a pull request.
- Be kind and constructive — see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- By submitting a contribution, you agree that it is licensed under the project's [Apache License 2.0](LICENSE).
