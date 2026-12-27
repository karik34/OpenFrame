"""Declarative ComfyUI workflow pack adapter."""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, ConfigDict, Field

from openframe.hashing import sha256_file
from openframe.providers.base import ImageProvider, ImageRequest, ImageResult


class ComfyUIInputMapping(BaseModel):
    """Maps a logical OpenFrame parameter onto a ComfyUI API graph node input."""

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(description="String node ID key in `workflow_api.json`.")
    input_key: str = Field(description="Input field name inside that node's `inputs` mapping.")
    default: Any = Field(default=None, description="Fallback value when OpenFrame supplies None.")


class ComfyUIAdapterSpec(BaseModel):
    """Declarative `adapter.yaml` descriptor paired with a ComfyUI API workflow JSON."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="Short workflow pack identifier.")
    description: str = Field(default="", description="Human-readable workflow description.")
    workflow_file: str = Field(default="workflow_api.json", description="Relative path to ComfyUI API JSON.")
    output_node_id: str = Field(description="Node ID emitting the generated image list in `/history`.")
    inputs: dict[str, ComfyUIInputMapping] = Field(
        default_factory=dict,
        description="Logical OpenFrame input name -> ComfyUI node input target.",
    )


def load_comfyui_pack(workflow_dir: Path) -> tuple[ComfyUIAdapterSpec, dict[str, Any], Path, Path]:
    """Load `adapter.yaml` and its referenced workflow JSON from `workflow_dir`."""
    adapter_path = workflow_dir / "adapter.yaml"
    if not adapter_path.is_file():
        raise FileNotFoundError(f"ComfyUI adapter descriptor not found: {adapter_path}")
    raw_spec = yaml.safe_load(adapter_path.read_text(encoding="utf-8"))
    spec = ComfyUIAdapterSpec.model_validate(raw_spec)

    workflow_path = workflow_dir / spec.workflow_file
    if not workflow_path.is_file():
        raise FileNotFoundError(f"ComfyUI workflow JSON not found: {workflow_path}")
    workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    if not isinstance(workflow, dict):
        raise ValueError(f"ComfyUI workflow JSON must be an object mapping node IDs: {workflow_path}")
    return spec, workflow, adapter_path, workflow_path


def compile_comfyui_workflow(
    workflow: dict[str, Any],
    spec: ComfyUIAdapterSpec,
    values: dict[str, Any],
) -> dict[str, Any]:
    """Deep-copy `workflow` and patch logical input values according to `spec`."""
    compiled = copy.deepcopy(workflow)
    for logical_name, mapping in spec.inputs.items():
        if mapping.node_id not in compiled:
            raise ValueError(
                f"ComfyUI adapter '{spec.name}' maps input '{logical_name}' to missing node_id "
                f"'{mapping.node_id}'."
            )
        node = compiled[mapping.node_id]
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            raise ValueError(
                f"ComfyUI node '{mapping.node_id}' must be a mapping containing an 'inputs' dict."
            )
        val = values.get(logical_name)
        if val is None:
            val = mapping.default
        if val is not None:
            node["inputs"][mapping.input_key] = val
    return compiled


def resolve_workflow_dir(raw_path: str, project_root: Path | None = None) -> Path:
    """Resolve `workflow_dir` relative to cwd, `project_root`, or OpenFrame's bundled repo root."""
    candidate = Path(raw_path)
    if candidate.is_absolute() and candidate.is_dir():
        return candidate
    search_bases: list[Path] = [Path.cwd()]
    if project_root is not None:
        search_bases.insert(0, project_root)
    # Bundled repository root: src/openframe/providers/comfyui.py -> parents[3]
    repo_root = Path(__file__).resolve().parents[3]
    search_bases.append(repo_root)
    for base in search_bases:
        resolved = (base / candidate).resolve()
        if resolved.is_dir():
            return resolved
    return (project_root or Path.cwd()) / candidate


class ComfyUIImageProvider(ImageProvider):
    """Executes declarative ComfyUI workflow packs against a local or remote ComfyUI server."""

    def __init__(
        self,
        options: dict[str, Any] | None = None,
        client: httpx.Client | None = None,
        project_root: Path | None = None,
    ) -> None:
        opts = options or {}
        self.base_url = str(opts.get("base_url", "http://127.0.0.1:8188")).rstrip("/")
        raw_wf_dir = str(opts.get("workflow_dir", "workflows/comfyui/sdxl-keyframe"))
        self.workflow_dir = resolve_workflow_dir(raw_wf_dir, project_root=project_root)
        self.poll_interval_sec = float(opts.get("poll_interval_sec", 0.5))
        self.timeout_sec = float(opts.get("timeout_sec", 300.0))
        self._client = client

    def _load_pack(self) -> tuple[ComfyUIAdapterSpec, dict[str, Any], Path, Path]:
        return load_comfyui_pack(self.workflow_dir)

    def config_fingerprint(self) -> dict[str, Any]:
        spec, _, adapter_path, workflow_path = self._load_pack()
        return {
            "provider": "comfyui-image",
            "base_url": self.base_url,
            "workflow_name": spec.name,
            "adapter_sha256": sha256_file(adapter_path),
            "workflow_sha256": sha256_file(workflow_path),
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        url = f"{self.base_url}{path}"
        if self._client is not None:
            response = self._client.request(method, url, timeout=self.timeout_sec, **kwargs)
        else:
            with httpx.Client(timeout=self.timeout_sec) as client:
                response = client.request(method, url, **kwargs)
        response.raise_for_status()
        return response

    def generate(self, request: ImageRequest, output_path: Path) -> ImageResult:
        spec, workflow, _, _ = self._load_pack()
        prompt_text = f"{request.prompt}, {request.style}".strip(", ") if request.style else request.prompt
        compiled = compile_comfyui_workflow(
            workflow,
            spec,
            {
                "prompt": prompt_text,
                "negative_prompt": request.negative_prompt,
                "seed": request.seed,
                "width": request.width,
                "height": request.height,
            },
        )

        submit_resp = self._request("POST", "/prompt", json={"prompt": compiled})
        prompt_id = submit_resp.json()["prompt_id"]

        deadline = time.monotonic() + self.timeout_sec
        image_info: dict[str, Any] | None = None
        while time.monotonic() <= deadline:
            hist_resp = self._request("GET", f"/history/{prompt_id}")
            history = hist_resp.json()
            entry = history.get(prompt_id)
            if isinstance(entry, dict):
                outputs = entry.get("outputs", {})
                node_out = outputs.get(spec.output_node_id, {})
                images = node_out.get("images") or []
                if images:
                    image_info = images[0]
                    break
            if self.poll_interval_sec > 0:
                time.sleep(self.poll_interval_sec)

        if image_info is None:
            raise TimeoutError(
                f"ComfyUI prompt '{prompt_id}' did not emit images on node '{spec.output_node_id}' "
                f"within {self.timeout_sec}s."
            )

        params = {
            "filename": image_info["filename"],
            "subfolder": image_info.get("subfolder", ""),
            "type": image_info.get("type", "output"),
        }
        view_resp = self._request("GET", "/view", params=params)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(view_resp.content)
        return ImageResult(
            image_path=output_path,
            width=request.width,
            height=request.height,
            metadata={"prompt_id": prompt_id, "workflow": spec.name, "seed": request.seed},
        )
