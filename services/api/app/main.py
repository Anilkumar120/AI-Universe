from pathlib import Path
from uuid import uuid4
from io import BytesIO
import os
import secrets
import mimetypes
import re
import hmac
import time
import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException, Header, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps
from .config import settings
from .schemas import (ChatRequest, JobRequest, ConversationCreate, ConversationMessageCreate, ConversationMessageUpdate)
from .agent import chat, _model_ids, _model_urls
from .generation import generation_capabilities, submit_generation_job, refresh_comfyui_job, open_comfyui_asset
from .store import (
    create_conversation, create_job, create_message,
    delete_conversation, get_conversation, get_job, list_conversations, list_jobs,
    register_upload, update_message, user_owns_upload,
)

app = FastAPI(title="Super-Fast AI Agent API", version="0.9.1")
origins = [x.strip() for x in settings.cors_origins.split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"],
)


async def require_api_token(authorization: str | None = Header(default=None)):
    expected = settings.api_auth_token.strip()
    if not expected:
        if settings.app_env.lower() == "production" or os.environ.get("VERCEL") == "1":
            raise HTTPException(status_code=503, detail="API_AUTH_TOKEN must be configured in production.")
        return
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API bearer token.")


async def require_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_user_timestamp: str | None = Header(default=None, alias="X-User-Timestamp"),
    x_user_signature: str | None = Header(default=None, alias="X-User-Signature"),
) -> str:
    secret = settings.auth_shared_secret.strip()
    if not secret:
        raise HTTPException(status_code=503, detail="User authentication is not configured.")
    if not x_user_id or not re.fullmatch(r"[A-Za-z0-9._:-]{1,255}", x_user_id):
        raise HTTPException(status_code=401, detail="A valid signed user identity is required.")
    try:
        timestamp = int(x_user_timestamp or "")
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user identity timestamp.")
    if abs(int(time.time()) - timestamp) > 60:
        raise HTTPException(status_code=401, detail="User identity timestamp has expired.")
    expected = hmac.new(
        secret.encode(), f"{x_user_id}:{timestamp}".encode(), "sha256"
    ).hexdigest()
    if not x_user_signature or not secrets.compare_digest(x_user_signature, expected):
        raise HTTPException(status_code=401, detail="Invalid signed user identity.")
    return x_user_id


@app.get("/", tags=["system"], summary="API overview")
@app.get("/api", tags=["system"], summary="API overview", include_in_schema=False)
async def home():
    return {
        "name": "Super-Fast AI Agent API", "version": app.version, "status": "running",
        "docs": "/docs", "health": "/health", "agent_status": "/api/agent/status",
        "generation_capabilities": "/api/generation/capabilities",
        "conversations": "/api/conversations",
    }


@app.get("/health", tags=["system"], summary="Health check")
async def health():
    return {"ok": True, "service": "super-fast-ai-agent-api", "version": app.version,
            "llm_configured": bool(settings.local_llm_base_url and settings.local_llm_model)}


@app.get("/api/agent/status", tags=["agent"], dependencies=[Depends(require_api_token)])
async def agent_status():
    base = settings.local_llm_base_url.rstrip("/")
    configured_model = settings.local_llm_model.strip()
    if not base or not configured_model:
        return {
            "configured": False,
            "reachable": False,
            "message": (
                "No language model is configured on the FastAPI server. Set "
                "LOCAL_LLM_BASE_URL and LOCAL_LLM_MODEL in the API deployment environment "
                "and redeploy. A .env file on your PC does not configure a remote server; "
                "the model URL must be reachable from the API server."
            ),
        }
    _, models_url = _model_urls(base)
    headers = {}
    api_key = (settings.local_llm_api_key or "").strip()
    if api_key and api_key.lower() not in {"not-needed", "none", "null"}:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            response = await client.get(models_url, headers=headers)
        if not response.is_success:
            return {"configured": True, "reachable": True, "base_url": base,
                    "configured_model": configured_model, "upstream_status": response.status_code,
                    "upstream_body": response.text[:1200],
                    "message": (
                        "The model server responded, but its model list endpoint returned an error. "
                        "Chat will still try the configured model."
                    )}
        payload = response.json()
        model_ids = _model_ids(payload) if isinstance(payload, dict) else []
        return {"configured": True, "reachable": True, "base_url": base,
                "configured_model": configured_model, "available_models": model_ids,
                "configured_model_matches": configured_model in model_ids if model_ids else None}
    except (httpx.RequestError, ValueError) as exc:
        return {"configured": True, "reachable": False, "base_url": base,
                "configured_model": configured_model, "error": type(exc).__name__, "message": str(exc)[:500]}


@app.get("/api/generation/capabilities", dependencies=[Depends(require_api_token)])
async def generation_status():
    result = generation_capabilities()
    base = settings.comfyui_base_url.strip().rstrip("/")
    providers = result["providers"]
    comfy_reachable = False
    if base:
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(f"{base}/system_stats")
            comfy_reachable = response.is_success
        except httpx.RequestError:
            pass
        result["comfyui_reachable"] = comfy_reachable
        for kind, mode in result["modes"].items():
            hosted_ready = providers["openai_images"] if kind == "image" else providers["gemini_video"]
            mode["ready"] = bool(
                (comfy_reachable and mode["workflow_configured"])
                or hosted_ready
            )
        result["reachable"] = bool(
            comfy_reachable or providers["openai_images"] or providers["gemini_video"]
        )
        if not comfy_reachable:
            result["note"] += " ComfyUI is unreachable; procedural CPU output will not be substituted for it."
    else:
        for kind, mode in result["modes"].items():
            hosted_ready = providers["openai_images"] if kind == "image" else providers["gemini_video"]
            mode["ready"] = bool(hosted_ready or (settings.cpu_generation_enabled and not hosted_ready))
        result["reachable"] = bool(
            providers["openai_images"] or providers["gemini_video"] or settings.cpu_generation_enabled
        )
    return result


@app.post("/api/agent/chat", tags=["agent"], dependencies=[Depends(require_api_token)])
async def agent_chat(body: ChatRequest, user_id: str = Depends(require_user)):
    try:
        result = await chat(body.message, mode=body.mode, history=[turn.model_dump() for turn in body.history])
        return result if isinstance(result, dict) and "reply" in result else {"reply": str(result)}
    except Exception as exc:
        raise HTTPException(status_code=502, detail={"message": "Local model request failed.",
            "error": type(exc).__name__, "reason": str(exc)[:1500]}) from exc


@app.get("/api/agent/usage", dependencies=[Depends(require_api_token)])
async def agent_usage(user_id: str = Depends(require_user)):
    return {"unlimited": True, "limit": None, "remaining": None}


@app.post("/api/jobs", dependencies=[Depends(require_api_token)])
async def new_job(body: JobRequest, user_id: str = Depends(require_user)):
    if body.kind not in {"image", "video", "cartoon"}:
        raise HTTPException(status_code=422, detail="This generation endpoint currently accepts image, video, or cartoon jobs.")
    if body.input_asset_id and not user_owns_upload(body.input_asset_id, user_id):
        raise HTTPException(status_code=404, detail="Uploaded reference media not found.")
    if body.audio_asset_id and not user_owns_upload(body.audio_asset_id, user_id):
        raise HTTPException(status_code=404, detail="Uploaded soundtrack not found.")
    job = create_job(body.kind, body.prompt, user_id)
    result = await submit_generation_job(job, body.model_dump())
    return result


@app.get("/api/jobs", dependencies=[Depends(require_api_token)])
async def jobs(user_id: str = Depends(require_user)):
    return {"items": list_jobs(user_id)}


@app.get("/api/conversations", dependencies=[Depends(require_api_token)])
async def conversations(user_id: str = Depends(require_user)):
    return {"items": list_conversations(user_id)}


@app.post("/api/conversations", dependencies=[Depends(require_api_token)])
async def new_conversation(body: ConversationCreate, user_id: str = Depends(require_user)):
    return create_conversation(user_id, body.title)


@app.get("/api/conversations/{conversation_id}", dependencies=[Depends(require_api_token)])
async def conversation_detail(conversation_id: str, user_id: str = Depends(require_user)):
    result = get_conversation(conversation_id, user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return result


@app.post("/api/conversations/{conversation_id}/messages", dependencies=[Depends(require_api_token)])
async def conversation_add_message(conversation_id: str, body: ConversationMessageCreate, user_id: str = Depends(require_user)):
    for asset_id in (body.reference_asset_id, body.audio_asset_id):
        if asset_id and not user_owns_upload(asset_id, user_id):
            raise HTTPException(status_code=404, detail="Uploaded media not found.")
    if body.job_id and not get_job(body.job_id, user_id):
        raise HTTPException(status_code=404, detail="Job not found.")
    message = create_message(
        conversation_id, user_id, body.role, body.content, mode=body.mode,
        job_id=body.job_id, status=body.status, model=body.model,
        reference_asset_id=body.reference_asset_id, audio_asset_id=body.audio_asset_id,
    )
    if message is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return message


@app.patch("/api/conversations/{conversation_id}/messages/{message_id}", dependencies=[Depends(require_api_token)])
async def conversation_update_message(conversation_id: str, message_id: str, body: ConversationMessageUpdate, user_id: str = Depends(require_user)):
    message = update_message(conversation_id, message_id, user_id, **body.model_dump(exclude_unset=True))
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    return message


@app.delete("/api/conversations/{conversation_id}", dependencies=[Depends(require_api_token)])
async def conversation_remove(conversation_id: str, user_id: str = Depends(require_user)):
    if not delete_conversation(conversation_id, user_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True, "id": conversation_id}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_api_token)])
async def job_status(job_id: str, user_id: str = Depends(require_user)):
    job = get_job(job_id, user_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return await refresh_comfyui_job(job)


@app.get("/api/jobs/{job_id}/assets/{asset_index}", dependencies=[Depends(require_api_token)])
async def job_asset(job_id: str, asset_index: int, request: Request, download: bool = Query(default=False), user_id: str = Depends(require_user)):
    job = get_job(job_id, user_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    assets = (job.get("result") or {}).get("assets") or []
    if asset_index < 0 or asset_index >= len(assets):
        raise HTTPException(status_code=404, detail="Generated asset is not available yet.")
    selected = assets[asset_index]
    if selected.get("storage") == "local":
        relative = Path(str(selected.get("relative_path") or ""))
        generated_root = settings.absolute_generated_dir.resolve()
        file_path = (generated_root / relative).resolve()
        if not file_path.is_relative_to(generated_root) or not file_path.is_file():
            raise HTTPException(status_code=404, detail="Generated local asset was not found.")
        filename = file_path.name.replace('"', "").replace("\r", "").replace("\n", "")
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        file_size = file_path.stat().st_size
        range_header = request.headers.get("range")
        start, end, status_code = 0, max(0, file_size - 1), 200
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match or file_size == 0:
                raise HTTPException(status_code=416, detail="Invalid byte range.", headers={"Content-Range": f"bytes */{file_size}"})
            first, last = match.groups()
            if first:
                start = int(first)
                end = int(last) if last else file_size - 1
            elif last:
                suffix = int(last)
                start = max(0, file_size - suffix)
                end = file_size - 1
            if start >= file_size or end < start:
                raise HTTPException(status_code=416, detail="Requested byte range is not satisfiable.", headers={"Content-Range": f"bytes */{file_size}"})
            end = min(end, file_size - 1)
            status_code = 206

        remaining = end - start + 1
        def local_chunks():
            with file_path.open("rb") as stream:
                stream.seek(start)
                left = remaining
                while left > 0:
                    chunk = stream.read(min(1024 * 256, left))
                    if not chunk:
                        break
                    left -= len(chunk)
                    yield chunk

        disposition = "attachment" if download else "inline"
        headers = {
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "private, max-age=60",
            "Accept-Ranges": "bytes",
            "Content-Length": str(remaining),
        }
        if status_code == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        return StreamingResponse(local_chunks(), status_code=status_code, media_type=content_type, headers=headers)

    asset = await open_comfyui_asset(job, asset_index, request.headers.get("range"))
    if asset is None:
        raise HTTPException(status_code=404, detail="Generated asset is not available yet.")
    client, upstream, content_type, filename = asset

    async def stream_asset():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    safe_filename = filename.replace('"', "").replace("\r", "").replace("\n", "")
    disposition = "attachment" if download else "inline"
    response_headers = {
        "Content-Disposition": f'{disposition}; filename="{safe_filename}"',
        "Cache-Control": "private, max-age=60",
        "Accept-Ranges": upstream.headers.get("accept-ranges", "bytes"),
    }
    for header_name in ("content-range", "content-length"):
        header_value = upstream.headers.get(header_name)
        if header_value:
            response_headers[header_name.title()] = header_value
    return StreamingResponse(stream_asset(), status_code=upstream.status_code, media_type=content_type,
        headers=response_headers)


# Raster formats are decoded with Pillow and normalized to PNG before storage.
# This keeps reference-image processing consistent for Image, Video and 3D modes.
RASTER_IMAGE_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".bmp", ".gif",
    ".tif", ".tiff", ".ico", ".avif", ".heic", ".heif",
}
MEDIA_FILE_SUFFIXES = {
    ".mp4", ".mov", ".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".pdf", ".txt",
}

# Optional decoders: when installed, Pillow can also read HEIC/HEIF and AVIF.
try:  # pragma: no cover - depends on optional deployment packages
    import pillow_heif  # type: ignore
    pillow_heif.register_heif_opener()
except ImportError:
    pass
try:  # pragma: no cover - depends on optional deployment packages
    import pillow_avif  # type: ignore  # noqa: F401
except ImportError:
    pass


@app.post("/api/uploads", dependencies=[Depends(require_api_token)])
async def upload(file: UploadFile = File(...), user_id: str = Depends(require_user)):
    original_name = Path(file.filename or "upload").name
    source_suffix = Path(original_name).suffix.lower()
    is_image = source_suffix in RASTER_IMAGE_SUFFIXES
    if not is_image and source_suffix not in MEDIA_FILE_SUFFIXES:
        supported = "PNG, JPG/JPEG, JFIF, WEBP, BMP, GIF, TIFF, ICO, MP4, MOV, WEBM, WAV, MP3, M4A, OGG, FLAC, PDF and TXT"
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{source_suffix or '(no extension)'}'. Supported formats: {supported}. SVG is not accepted as an image; export it as PNG or JPG.",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_mb} MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    # Normalize all accepted raster images to PNG. This removes extension/mime
    # mismatches (e.g. JFIF/TIFF/BMP/GIF) and ensures the generation engine can read them.
    if is_image:
        try:
            with Image.open(BytesIO(content)) as source_image:
                source_image.seek(0)  # first frame for animated GIFs
                if source_image.width * source_image.height > 50_000_000:
                    raise HTTPException(status_code=413, detail="Image dimensions are too large (maximum 50 megapixels).")
                source_image.load()
                normalized = ImageOps.exif_transpose(source_image)
                has_alpha = "A" in normalized.getbands() or "transparency" in normalized.info
                normalized = normalized.convert("RGBA" if has_alpha else "RGB")
                output = BytesIO()
                normalized.save(output, format="PNG", optimize=True)
                content = output.getvalue()
                if len(content) > max_bytes:
                    raise HTTPException(status_code=413, detail=f"Normalized PNG exceeds the {settings.max_upload_mb} MB upload limit. Use a smaller image.")
                suffix = ".png"
        except HTTPException:
            raise
        except Exception as exc:
            if source_suffix in {".avif", ".heic", ".heif"}:
                hint = "This image format needs an optional decoder. Install 'pillow-heif' for HEIC/HEIF or 'pillow-avif-plugin' for AVIF, or convert the image to PNG/JPG."
            else:
                hint = "The image could not be decoded. Please upload a valid PNG, JPG/JPEG, WEBP, BMP, GIF or TIFF image."
            raise HTTPException(status_code=415, detail=hint) from exc
    else:
        suffix = source_suffix

    folder = settings.absolute_upload_dir
    folder.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid4().hex}{suffix}"
    (folder / safe_name).write_bytes(content)
    content_type = mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
    try:
        register_upload(safe_name, user_id, content_type)
    except Exception:
        (folder / safe_name).unlink(missing_ok=True)
        raise
    return {
        "id": safe_name,
        "filename": original_name,
        "size": len(content),
        "status": "stored",
        "normalized": bool(is_image),
        "content_type": content_type,
    }


@app.get("/api/uploads/{file_id}", dependencies=[Depends(require_api_token)])
async def uploaded_asset(file_id: str, request: Request, download: bool = Query(default=False), user_id: str = Depends(require_user)):
    # Only serve application-generated UUID filenames; never accept arbitrary paths.
    if not re.fullmatch(r"[a-f0-9]{32}\.(png|jpg|jpeg|webp|mp4|mov|webm|wav|mp3|m4a|ogg|flac|pdf|txt)", file_id):
        raise HTTPException(status_code=404, detail="Uploaded media not found.")
    if not user_owns_upload(file_id, user_id):
        raise HTTPException(status_code=404, detail="Uploaded media not found.")
    folder = settings.absolute_upload_dir.resolve()
    file_path = (folder / file_id).resolve()
    if not file_path.is_relative_to(folder) or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Uploaded media not found.")

    file_size = file_path.stat().st_size
    start, end, status_code = 0, max(0, file_size - 1), 200
    range_header = request.headers.get("range")
    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match or (not match.group(1) and not match.group(2)):
            raise HTTPException(status_code=416, detail="Invalid byte range.")
        if not match.group(1):
            suffix_length = int(match.group(2))
            start = max(0, file_size - suffix_length)
        else:
            start = int(match.group(1))
            if match.group(2):
                end = int(match.group(2))
        if start >= file_size or start > end:
            return StreamingResponse(iter(()), status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
        end = min(end, file_size - 1)
        status_code = 206

    remaining = end - start + 1
    def stream_file():
        with file_path.open("rb") as stream:
            stream.seek(start)
            left = remaining
            while left > 0:
                chunk = stream.read(min(256 * 1024, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    content_type = mimetypes.guess_type(file_id)[0] or "application/octet-stream"
    disposition = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": f'{disposition}; filename="{file_id}"',
        "Accept-Ranges": "bytes",
        "Content-Length": str(remaining),
        "Cache-Control": "private, no-store",
    }
    if status_code == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    return StreamingResponse(stream_file(), status_code=status_code, media_type=content_type, headers=headers)
