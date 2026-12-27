# ADR-0001: Files Over Databases and Reproducible Lockfile

- **Status:** Accepted
- **Date:** 2026-12-27

## Context

Video production tools commonly trap user projects inside opaque binary project files or proprietary databases. That breaks diffing, collaboration, long-term archival, and reproducible headless builds.

## Decision

Every OpenFrame project is a self-contained directory of human-readable files:

- Creative intent: `openframe.yaml`, `research/brief.yaml`, `script/narrative.md`, `scenes/*.yaml`.
- Execution binding (no secrets): `profiles.yaml`.
- Derived timeline IR: `timeline.json`.
- Provenance & caching state: `openframe.lock.json`, storing canonical SHA-256 cache keys and streaming SHA-256 hashes of output assets.
- Media outputs: `assets/` (versioned by take hash so prior takes are never overwritten) and `exports/`.

## Consequences

- **Pros:** Git-friendly, transparent, debuggable, trivial to back up, and enables deterministic incremental builds across both CLI and Web Studio.
- **Cons:** Large binary assets under `assets/` require Git LFS or external sync if teams commit rendered media to Git alongside YAML files.
