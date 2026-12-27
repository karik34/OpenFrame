# ADR-0002: Capability-Based Provider and Renderer Adapters

- **Status:** Accepted
- **Date:** 2026-12-27

## Context

AI models and media rendering stacks change rapidly. Coupling pipeline stages directly to a single vendor SDK (or a single local tool) creates lock-in and prevents contributors from plugging in self-hosted models.

## Decision

Define narrow capability interfaces in `src/openframe/providers/base.py` (`TextProvider`, `SpeechProvider`, `AlignmentProvider`, `ImageProvider`, `VideoProvider`) and `src/openframe/renderers/base.py` (`Renderer`).

1. **Two tiers of extensibility:**
   - **Code plugins:** Subclasses registered in `ProviderRegistry` (built-ins, Python entry points under `openframe.providers`, or `package.module:ClassName` strings in `profiles.yaml`).
   - **Declarative workflow packs:** ComfyUI API JSON graphs paired with `adapter.yaml` input mappings so media creators can add workflows without writing Python code.
2. **Environment separation:** `profiles.yaml` binds capabilities to providers independently from creative scene files. Secrets are never stored in YAML; adapters read environment variable names (`api_key_env`).
3. **Cache soundness:** Every adapter implements `config_fingerprint()` returning deterministic, non-secret settings (model name, workflow file hashes, endpoint URL) included in DAG cache keys.

## Consequences

- **Pros:** Zero vendor lock-in; identical projects run offline with `local-mock`, on local GPUs with `Ollama` + `ComfyUI`, or against remote OpenAI-compatible APIs.
- **Cons:** Capability interfaces intentionally expose common denominators; provider-specific tuning lives inside each adapter's `options` block or declarative workflow graph.
