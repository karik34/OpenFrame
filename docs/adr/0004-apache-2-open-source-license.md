# ADR-0004: Apache License 2.0

- **Status:** Accepted
- **Date:** 2026-12-27

## Context

OpenFrame is a long-term, community-developed open-source project designed around modular plugins, declarative workflows, and broad adoption without vendor lock-in. We need a well-known, OSI-approved open-source license that is easy for individuals, creators, and organizations to adopt and contribute to.

## Decision

License OpenFrame under the **Apache License, Version 2.0** (`LICENSE`).

### Plain-English Summary

If you are not a lawyer, here is what Apache 2.0 means for OpenFrame:

- **Free to use anywhere:** Anyone can use, self-host, study, modify, and share OpenFrame for personal, educational, community, or commercial video production.
- **Friendly to plugins and contributors:** Developers can write open-source or custom plugins and workflow packs without legal ambiguity.
- **Credit & transparency required:** Anyone who redistributes OpenFrame or modified versions must keep the license notice and note their changes.
- **Built-in patent protection:** When contributors submit code, they also grant users a license to any patents covering their specific contribution, protecting the community from patent surprises (unlike the simpler MIT license, which does not state this explicitly).
- **No warranty:** OpenFrame is provided "as is", protecting contributors from liability.

## Consequences

- **Pros:** Widely trusted standard across major open-source ecosystems (Kubernetes, TensorFlow, PyTorch-adjacent tools, ComfyUI integrations), permissive, and includes an explicit patent grant.
- **Cons:** Does not force proprietary forks to open-source their own modifications (unlike GPLv3/AGPLv3). For a modular creator platform that encourages diverse third-party adapters and workflows, permissive adoption outweighs strict copyleft friction.
