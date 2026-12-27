# OpenFrame Web Studio (Milestone 2)

**OpenFrame Studio** is the local browser-based React + TypeScript (Vite) interface running directly on top of OpenFrame's Python Core Engine (`src/openframe/`) and FastAPI server (`openframe serve`).

## Design Contract

- **No separate database or pipeline:** Every edit in the Studio writes directly to `openframe.yaml`, `research/brief.yaml`, `script/narrative.md`, `scenes/*.yaml`, `timeline.json`, and `openframe.lock.json`.
- **Single source of truth schemas:** `openframe schema --out-dir studio/src/schemas` exports JSON Schemas from Python Pydantic v2 models into `studio/src/schemas/`. TypeScript imports those schemas directly for motion/transition enums, descriptions, and the in-app JSON Schema Inspector.
- **Vanilla CSS design system:** Built with modern cascade layers, `light-dark()` theme tokens, container queries, native `<dialog>` modals, and zero TailwindCSS dependency.

## Development Commands

```bash
# Install dependencies
pnpm --dir studio install

# Sync JSON Schemas from Python Pydantic models
openframe schema --out-dir studio/src/schemas

# Type-check, test, and build production bundle
pnpm --dir studio run typecheck
pnpm --dir studio test
pnpm --dir studio run build

# Run Vite dev server (proxies /api -> http://127.0.0.1:8420)
pnpm --dir studio run dev
```

Once built, running `openframe serve ./projects --port 8420` serves both the FastAPI/SSE backend and `studio/dist/` from a single process.
