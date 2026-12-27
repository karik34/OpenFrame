"""Provenance and incremental cache lockfile schema (`openframe.lock.json`)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NodeLockEntry(BaseModel):
    """Recorded provenance and content-addressed cache state for one DAG node."""

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(description="Unique DAG node identifier.")
    stage: str = Field(description="Pipeline stage owning this node.")
    cache_key: str = Field(description="SHA-256 digest of canonical inputs and adapter fingerprints.")
    provider: str = Field(description="Adapter identifier(s) used to produce outputs.")
    outputs: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping from project-relative POSIX output path to file SHA-256 digest.",
    )
    updated_at: str = Field(description="ISO-8601 UTC timestamp when this node was last built.")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional non-secret provenance data.")


class Lockfile(BaseModel):
    """Project lockfile recording reproducible DAG build provenance."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="0.1", description="Lockfile schema version.")
    project_slug: str = Field(description="Owning project slug.")
    nodes: dict[str, NodeLockEntry] = Field(
        default_factory=dict,
        description="Map of node_id to provenance lock entry.",
    )
