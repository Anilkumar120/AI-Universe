"""ComfyUI adapter for self-hosted image/video workflows.

Workflows must be exported from ComfyUI using its API format and contain
{{PROMPT}}, {{NEGATIVE_PROMPT}}, {{SEED}}, {{WIDTH}}, {{HEIGHT}} placeholders
in the relevant node input values.
"""
import asyncio
import json
import mimetypes
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import uuid4
import httpx
from .config import PROJECT_ROOT, settings
from .store import update_job, get_job
from .cpu_generation import submit_cpu_generation
from .hosted_generation import hosted_provider_for_kind, queue_hosted_generation



_CPU_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-cpu-render")

def _run_cpu_job(job: dict, request_data: dict) -> None:
    try:
        submit_cpu_generation(job, request_data)
    except Exception as exc:
        update_job(job["id"], status="failed", progress=0, engine="CPU prompt-directed renderer",
                   error=f"CPU renderer failed: {type(exc).__name__}: {str(exc)[:1000]}")

def _queue_cpu_generation(job: dict, request_data: dict) -> dict:
    update_job(job["id"], status="queued", progress=1, engine="CPU prompt-directed renderer",
               error=None, result={"engine": "CPU prompt-directed renderer", "assets": [],
                                   "note": "Your CPU render is queued. The preview will appear when rendering finishes."})
    _CPU_POOL.submit(_run_cpu_job, job, request_data)
    return get_job(job["id"]) or job

def _workflow_setting(kind: str) -> str:
    if kind == "image":
        return settings.comfyui_image_workflow
    if kind == "video":
        return settings.comfyui_video_workflow
    if kind == "cartoon":
        return settings.comfyui_cartoon_workflow or settings.comfyui_video_workflow
    return ""


def _workflow_path(kind: str) -> Path | None:
    configured = _workflow_setting(kind).strip()
    if not configured:
        return None
    path = Path(configured)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _normalize_generation_request(kind: str, request_data: dict) -> dict:
    if request_data.get("input_asset_id"):
        return request_data
    requested_mode = request_data.get("generation_mode")
    if kind == "image" and requested_mode == "image-to-image":
        fallback_mode = "text-to-image"
    elif kind in {"video", "cartoon"} and requested_mode in {
        "image-to-video", "text-and-image-to-video",
    }:
        fallback_mode = "text-to-video"
    else:
        return request_data
    return {**request_data, "generation_mode": fallback_mode}


def _replace_placeholders(value: Any, values: dict[str, Any]):
    if isinstance(value, dict):
        return {key: _replace_placeholders(item, values) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_placeholders(item, values) for item in value]
    if isinstance(value, str):
        if value in values:
            return values[value]
        result = value
        for key, replacement in values.items():
            if isinstance(replacement, (str, int, float)):
                result = result.replace(key, str(replacement))
        return result
    return value


def generation_capabilities() -> dict:
    base = settings.comfyui_base_url.strip().rstrip("/")
    providers = {
        "openai_images": bool(settings.openai_api_key.strip()),
        "gemini_video": bool(settings.gemini_api_key.strip()),
    }
    modes = {}
    for kind in ("image", "video", "cartoon"):
        path = _workflow_path(kind)
        comfy_ready = bool(base and path and path.is_file())
        hosted_ready = providers["openai_images"] if kind == "image" else providers["gemini_video"]
        cpu_ready = bool(settings.cpu_generation_enabled and not base and not hosted_ready)
        modes[kind] = {
            "workflow_configured": bool(path and path.is_file()),
            "workflow_path_configured": bool(path),
            "comfyui_ready": comfy_ready,
            "hosted_ready": hosted_ready,
            "cpu_ready": cpu_ready,
            "ready": comfy_ready or hosted_ready or cpu_ready,
        }
    any_workflow = any(_workflow_path(kind) and _workflow_path(kind).is_file() for kind in ("image", "video", "cartoon"))
    engines = []
    if base and any_workflow:
        engines.append("ComfyUI")
    if providers["openai_images"]:
        engines.append("OpenAI Images")
    if providers["gemini_video"]:
        engines.append("Gemini Omni Video")
    if settings.cpu_generation_enabled and not base:
        engines.append("CPU procedural fallback")
    engine = " + ".join(engines) or "No generation engine configured"

    notes = []
    if providers["openai_images"]:
        notes.append(f"Images use {settings.openai_image_model} through OpenAI.")
    if providers["gemini_video"]:
        notes.append(
            f"Videos use {settings.gemini_video_model}. Clips longer than 15 seconds are made from "
            "multiple separately billed generations and stitched; continuity is not guaranteed. "
            "Video is generated at 16:9 or 9:16, then cropped to other selected aspect ratios."
        )
    if base and any_workflow and (providers["openai_images"] or providers["gemini_video"]):
        notes.append("Configured hosted API keys take priority for their matching media modes; ComfyUI handles other configured modes.")
    if settings.cpu_generation_enabled and not base:
        notes.append("Modes without a configured hosted provider use limited procedural CPU output.")
    if base and not any_workflow:
        notes.append("ComfyUI is configured, but no workflow files are available; matching hosted providers are used where configured.")
    if not notes:
        notes.append("Configure ComfyUI workflows or hosted model API keys for model-based media generation.")
    if len(engines) > 1:
        engine_mode = "mixed"
    elif base and any_workflow:
        engine_mode = "comfyui"
    elif providers["openai_images"] or providers["gemini_video"]:
        engine_mode = "hosted"
    elif settings.cpu_generation_enabled and not base:
        engine_mode = "cpu"
    else:
        engine_mode = "unavailable"
    return {
        "engine": engine,
        "engine_mode": engine_mode,
        "base_url_configured": bool(base),
        "base_url": base or None,
        "cpu_enabled": bool(settings.cpu_generation_enabled),
        "providers": providers,
        "reachable": any(mode["ready"] for mode in modes.values()),
        "modes": modes,
        "note": " ".join(notes),
    }


async def submit_generation_job(job: dict, request_data: dict) -> dict:
    kind = job["kind"]
    request_data = _normalize_generation_request(kind, request_data)
    base = settings.comfyui_base_url.strip().rstrip("/")
    workflow_path = _workflow_path(kind)
    workflow_ready = bool(base and workflow_path and workflow_path.is_file())

    provider = hosted_provider_for_kind(kind)
    if provider:
        return queue_hosted_generation(job, request_data, provider)
    if not workflow_ready and settings.cpu_generation_enabled and not base:
        return _queue_cpu_generation(job, request_data)

    if not base:
        return update_job(
            job["id"], status="needs_configuration",
            error="No generation engine is enabled. Configure a hosted model API key or set CPU_GENERATION_ENABLED=true.",
            progress=0,
        )
    if not workflow_path:
        return update_job(
            job["id"], status="needs_configuration",
            error=f"No ComfyUI workflow is configured for {kind}. Set the matching COMFYUI_*_WORKFLOW variable.",
            progress=0,
        )
    if not workflow_path.is_file():
        return update_job(
            job["id"], status="needs_configuration",
            error=f"Workflow file not found: {workflow_path}", progress=0,
        )

    try:
        workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return update_job(job["id"], status="failed", error=f"Could not read workflow JSON: {exc}")
    if not isinstance(workflow, dict) or not workflow:
        return update_job(job["id"], status="failed", error="Workflow must be a non-empty ComfyUI API-format JSON object.")

    seed = request_data.get("seed")
    values = {
        "{{PROMPT}}": job["prompt"],
        "{{NEGATIVE_PROMPT}}": request_data.get("negative_prompt") or "",
        "{{SEED}}": seed if seed is not None else 0,
        "{{WIDTH}}": request_data.get("width", 1024),
        "{{HEIGHT}}": request_data.get("height", 1024),
        "{{IMAGE_NAME}}": "",
        "{{IMAGE_SUBFOLDER}}": "",
    }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(settings.comfyui_timeout_seconds, connect=10.0),
            trust_env=False,
        ) as client:
            input_asset_id = request_data.get("input_asset_id")
            if input_asset_id:
                safe_id = Path(str(input_asset_id)).name
                if safe_id != input_asset_id:
                    return update_job(job["id"], status="failed", error="Invalid uploaded asset ID.")
                image_path = settings.absolute_upload_dir / safe_id
                if not image_path.is_file() or image_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                    return update_job(job["id"], status="failed", error="Reference image not found or unsupported.")
                with image_path.open("rb") as image_file:
                    upload_response = await client.post(
                        f"{base}/upload/image",
                        data={"type": "input", "overwrite": "true"},
                        files={"image": (image_path.name, image_file, mimetypes.guess_type(image_path.name)[0] or "application/octet-stream")},
                    )
                if not upload_response.is_success:
                    return update_job(job["id"], status="failed", error=f"ComfyUI image upload failed (HTTP {upload_response.status_code}): {upload_response.text[:1200]}")
                uploaded = upload_response.json()
                image_name = str(uploaded.get("name") or "")
                image_subfolder = str(uploaded.get("subfolder") or "")
                if not image_name:
                    return update_job(job["id"], status="failed", error="ComfyUI did not return an uploaded image name.")
                values["{{IMAGE_NAME}}"] = f"{image_subfolder}/{image_name}".strip("/")
                values["{{IMAGE_SUBFOLDER}}"] = image_subfolder

            workflow = _replace_placeholders(workflow, values)
            response = await client.post(
                f"{base}/prompt",
                json={"prompt": workflow, "client_id": "super-fast-ai-agent"},
            )
            if not response.is_success:
                return update_job(
                    job["id"], status="failed",
                    error=f"ComfyUI rejected workflow (HTTP {response.status_code}): {response.text[:2000]}",
                )
            payload = response.json()
            prompt_id = payload.get("prompt_id")
            if not prompt_id:
                return update_job(job["id"], status="failed", error=f"ComfyUI returned no prompt_id: {payload}")
            return update_job(
                job["id"], status="queued", progress=1,
                engine="ComfyUI", engine_prompt_id=prompt_id,
                queue_number=payload.get("number"),
                result={"engine": "ComfyUI", "prompt_id": prompt_id, "assets": []},
                error=None,
            )
    except httpx.RequestError as exc:
        return update_job(job["id"], status="failed", error=f"Cannot reach ComfyUI: {type(exc).__name__}: {exc}")


async def refresh_comfyui_job(job: dict) -> dict:
    prompt_id = job.get("engine_prompt_id")
    base = settings.comfyui_base_url.strip().rstrip("/")
    if not prompt_id or not base or job.get("status") in {"completed", "failed", "needs_configuration"}:
        return job
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            response = await client.get(f"{base}/history/{prompt_id}")
            if not response.is_success:
                return job
            history = response.json()
            entry = history.get(prompt_id) if isinstance(history, dict) else None
            if not isinstance(entry, dict):
                # ComfyUI commonly exposes active prompts in /queue before
                # they appear in /history. Report queued/running accurately.
                queue_response = await client.get(f"{base}/queue")
                if queue_response.is_success:
                    queue_data = queue_response.json()
                    running_items = queue_data.get("queue_running") or []
                    pending_items = queue_data.get("queue_pending") or []
                    running_match = next((item for item in running_items if isinstance(item, list) and len(item) > 1 and str(item[1]) == str(prompt_id)), None)
                    if running_match:
                        return update_job(job["id"], status="running", progress=max(job.get("progress", 1), 10), queue_number=None)
                    pending_index = next((index for index, item in enumerate(pending_items) if isinstance(item, list) and len(item) > 1 and str(item[1]) == str(prompt_id)), None)
                    if pending_index is not None:
                        return update_job(job["id"], status="queued", progress=max(job.get("progress", 1), 1), queue_number=pending_index + 1)
                return job
    except (httpx.RequestError, ValueError):
        return job

    status_obj = entry.get("status") or {}
    status_str = str(status_obj.get("status_str", "")).lower()
    if status_str in {"error", "failed"}:
        return update_job(job["id"], status="failed", error="ComfyUI workflow execution failed. Check the ComfyUI console.")

    outputs = entry.get("outputs") or {}
    assets = []
    for node_output in outputs.values():
        if not isinstance(node_output, dict):
            continue
        for output_type in ("images", "gifs", "videos", "audio"):
            for item in node_output.get(output_type, []) or []:
                if isinstance(item, dict) and item.get("filename"):
                    assets.append({
                        "filename": item["filename"],
                        "subfolder": item.get("subfolder", ""),
                        "type": item.get("type", "output"),
                        "media_type": output_type,
                    })

    completed = bool(status_obj.get("completed")) or status_str in {"success", "completed"}
    if completed:
        for index, asset in enumerate(assets):
            asset["asset_path"] = f"/api/jobs/{job['id']}/assets/{index}"
        return update_job(
            job["id"], status="completed", progress=100,
            result={"engine": "ComfyUI", "prompt_id": prompt_id, "assets": assets},
            error=None,
        )
    if assets:
        return update_job(job["id"], status="running", progress=max(job.get("progress", 1), 50),
                          result={"engine": "ComfyUI", "prompt_id": prompt_id, "assets": assets})
    return update_job(job["id"], status="running", progress=max(job.get("progress", 1), 5))


async def open_comfyui_asset(job: dict, asset_index: int, range_header: str | None = None):
    """Open a streaming ComfyUI asset response for the API proxy."""
    result = job.get("result") or {}
    assets = result.get("assets") or []
    if asset_index < 0 or asset_index >= len(assets):
        return None
    asset = assets[asset_index]
    params = {
        "filename": asset["filename"],
        "subfolder": asset.get("subfolder", ""),
        "type": asset.get("type", "output"),
    }
    base = settings.comfyui_base_url.strip().rstrip("/")
    client = httpx.AsyncClient(timeout=120, trust_env=False)
    try:
        request_headers = {"Range": range_header} if range_header else {}
        request = client.build_request("GET", f"{base}/view", params=params, headers=request_headers)
        response = await client.send(request, stream=True)
        if not response.is_success:
            await response.aread()
            await response.aclose()
            await client.aclose()
            return None
        content_type = response.headers.get("content-type") or mimetypes.guess_type(asset["filename"])[0] or "application/octet-stream"
        return client, response, content_type, asset["filename"]
    except httpx.RequestError:
        await client.aclose()
        return None
