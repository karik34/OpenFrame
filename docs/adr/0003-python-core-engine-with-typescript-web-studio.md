# ADR-0003: Python Core Engine with TypeScript Web Studio

- **Status:** Accepted
- **Date:** 2026-12-27

## Context

OpenFrame needs both a scriptable headless core engine that integrates smoothly with the open-source AI media ecosystem and an approachable visual Web Studio UI for timelines, storyboards, and take comparisons.

## Decision

- **Core Engine & CLI (Python 3.12+):** Built with Pydantic v2, Typer, Rich, httpx, and Pillow. This aligns directly with the self-hosted AI media community (`ComfyUI`, `Whisper`, local TTS, `OpenTimelineIO`, Blender scripting).
- **Web Studio UI (`studio/`, Milestone 2):** Built with TypeScript and React (Vite), communicating with the exact same Python core engine over a local HTTP/WebSocket API (FastAPI).
- **Single Source of Truth Contract:** `openframe schema` exports JSON Schemas directly from Pydantic models so TypeScript types and editor validation stay synchronized with the Python engine.

## Consequences

- **Pros:** Best-in-class ecosystem fit for both AI media tooling and interactive browser UIs without duplicating business logic across two runtimes.
- **Cons:** Contributors working on both layers need Python and Node.js toolchains installed.
