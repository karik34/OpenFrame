"""Tests for declarative ComfyUI workflow compilation and HTTP image adapter."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from openframe.providers.base import ImageRequest
from openframe.providers.comfyui import (
    ComfyUIImageProvider,
    compile_comfyui_workflow,
    load_comfyui_pack,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = REPO_ROOT / "workflows" / "comfyui" / "sdxl-keyframe"


def test_compile_bundled_sdxl_workflow_patches_all_inputs() -> None:
    spec, workflow, _, _ = load_comfyui_pack(PACK_DIR)
    compiled = compile_comfyui_workflow(
        workflow,
        spec,
        {
            "prompt": "sunlit mountain observatory at dawn",
            "negative_prompt": "text, watermark",
            "seed": 777,
            "width": 1024,
            "height": 576,
        },
    )

    # Original graph must remain untouched (deep-copied).
    assert workflow["6"]["inputs"]["text"] != "sunlit mountain observatory at dawn"

    assert compiled["6"]["inputs"]["text"] == "sunlit mountain observatory at dawn"
    assert compiled["7"]["inputs"]["text"] == "text, watermark"
    assert compiled["3"]["inputs"]["seed"] == 777
    assert compiled["5"]["inputs"]["width"] == 1024
    assert compiled["5"]["inputs"]["height"] == 576


def test_compile_workflow_rejects_missing_node_id() -> None:
    spec, workflow, _, _ = load_comfyui_pack(PACK_DIR)
    broken = dict(workflow)
    broken.pop("6")

    with pytest.raises(ValueError, match="missing node_id '6'"):
        compile_comfyui_workflow(broken, spec, {"prompt": "test"})


def test_comfyui_provider_end_to_end_with_mock_transport(tmp_path: Path) -> None:
    seen_requests: list[tuple[str, str]] = []
    submitted_payload: dict = {}
    fake_png = b"\x89PNG\r\n\x1a\nfake-png-bytes"

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path == "/prompt":
            nonlocal submitted_payload
            submitted_payload = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={"prompt_id": "abc-123"})
        if request.method == "GET" and request.url.path == "/history/abc-123":
            return httpx.Response(
                200,
                json={
                    "abc-123": {
                        "outputs": {
                            "9": {
                                "images": [
                                    {
                                        "filename": "openframe_00001_.png",
                                        "subfolder": "",
                                        "type": "output",
                                    }
                                ]
                            }
                        }
                    }
                },
            )
        if request.method == "GET" and request.url.path == "/view":
            assert request.url.params["filename"] == "openframe_00001_.png"
            return httpx.Response(200, content=fake_png, headers={"content-type": "image/png"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    provider = ComfyUIImageProvider(
        options={
            "base_url": "http://127.0.0.1:8188",
            "workflow_dir": str(PACK_DIR),
            "poll_interval_sec": 0.0,
        },
        client=client,
    )

    fp = provider.config_fingerprint()
    assert fp["workflow_name"] == "sdxl-keyframe"
    assert len(fp["adapter_sha256"]) == 64
    assert len(fp["workflow_sha256"]) == 64

    out_path = tmp_path / "keyframe.png"
    res = provider.generate(
        ImageRequest(
            prompt="futuristic workshop",
            negative_prompt="blurry",
            seed=99,
            width=640,
            height=360,
            style="editorial photography",
        ),
        out_path,
    )
    assert out_path.read_bytes() == fake_png
    assert res.metadata["prompt_id"] == "abc-123"
    assert submitted_payload["prompt"]["6"]["inputs"]["text"] == "futuristic workshop, editorial photography"
    assert submitted_payload["prompt"]["3"]["inputs"]["seed"] == 99
    assert submitted_payload["prompt"]["5"]["inputs"]["width"] == 640
    assert seen_requests == [
        ("POST", "/prompt"),
        ("GET", "/history/abc-123"),
        ("GET", "/view"),
    ]
