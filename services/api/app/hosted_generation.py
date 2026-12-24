"""Hosted image and video generation adapters.

OpenAI generates still images; Gemini Omni generates short video segments.
All provider calls run in a background worker and write final assets locally.
"""
from __future__ import annotations

import base64
import math
import mimetypes
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

from .config import settings
from .store import get_job, update_job


_HOSTED_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-hosted-media")
_OPENAI_IMAGES_URL = "https://api.openai.com/v1/images"
_GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_MIN_IMAGE_PIXELS = 655_360
_MAX_IMAGE_PIXELS = 8_294_400


def hosted_provider_for_kind(kind: str) -> str | None:
    if kind == "image" and settings.openai_api_key.strip():
        return "OpenAI Images"
    if kind in {"video", "cartoon"} and settings.gemini_api_key.strip():
        return "Gemini Omni Video"
    return None


def queue_hosted_generation(job: dict, request_data: dict, provider: str) -> dict:
    update_job(
        job["id"],
        status="queued",
        progress=1,
        engine=provider,
        error=None,
        result={
            "engine": provider,
            "assets": [],
            "note": "Your request is queued for hosted AI generation. Provider usage charges may apply.",
        },
    )
    _HOSTED_POOL.submit(_run_hosted_generation, job, request_data, provider)
    return get_job(job["id"]) or job


def _image_dimensions(request_data: dict) -> tuple[int, int]:
    width = max(256, min(3840, int(request_data.get("width") or 1024)))
    height = max(256, min(3840, int(request_data.get("height") or 1024)))
    pixels = width * height
    if pixels < _MIN_IMAGE_PIXELS:
        scale = math.sqrt(_MIN_IMAGE_PIXELS / pixels)
        width = math.ceil(width * scale / 16) * 16
        height = math.ceil(height * scale / 16) * 16
    while width * height > _MAX_IMAGE_PIXELS:
        width = max(256, (width - 16) // 16 * 16)
        height = max(256, (height - 16) // 16 * 16)
    return width, height


def _openai_quality(quality: str) -> str:
    if quality == "full-hd":
        return "max"
    return "high"


def _uploaded_image_path(asset_id: str) -> Path:
    safe_id = Path(str(asset_id)).name
    if safe_id != asset_id:
        raise ValueError("Invalid uploaded reference image ID.")
    image_path = settings.absolute_upload_dir / safe_id
    if not image_path.is_file() or image_path.suffix.lower() not in {
        ".png", ".jpg", ".jpeg", ".webp",
    }:
        raise ValueError("Uploaded reference image was not found or has an unsupported format.")
    return image_path


def _openai_image(prompt: str, request_data: dict, reference: bytes | None = None) -> bytes:
    width, height = _image_dimensions(request_data)
    quality = str(request_data.get("quality") or "sd")
    payload: dict[str, Any] = {
        "model": settings.openai_image_model,
        "prompt": prompt,
        "size": f"{width}x{height}",
        "quality": _openai_quality(quality),
        "complexity": "high",
        "output_format": "png",
    }
    if reference:
        payload["images"] = [{
            "image_url": "data:image/png;base64," + base64.b64encode(reference).decode("ascii"),
        }]
        payload["store"] = False

    endpoint = f"{_OPENAI_IMAGES_URL}/edits" if reference else f"{_OPENAI_IMAGES_URL}/generations"
    with httpx.Client(
        timeout=httpx.Timeout(settings.hosted_generation_timeout_seconds, connect=15.0),
        trust_env=False,
    ) as client:
        response = client.post(
            endpoint,
            headers={"Authorization": f"Bearer {settings.openai_api_key.strip()}"},
            json=payload,
        )
    if not response.is_success:
        raise RuntimeError(
            f"OpenAI image request failed (HTTP {response.status_code}): {response.text[:1200]}"
        )
    try:
        image_b64 = response.json()["data"][0]["b64_json"]
        image_bytes = base64.b64decode(image_b64, validate=True)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError("OpenAI returned no valid PNG image data.") from exc
    if not image_bytes:
        raise RuntimeError("OpenAI returned an empty image.")
    return image_bytes


def _video_segment_durations(duration_seconds: int) -> list[int]:
    duration = int(duration_seconds)
    if duration < 3:
        raise ValueError("Gemini video generation supports clips of at least 3 seconds.")
    if duration > 300:
        raise ValueError("Hosted AI video is limited to 5 minutes per job.")
    count = math.ceil(duration / 15)
    base, remainder = divmod(duration, count)
    return [base + (index < remainder) for index in range(count)]


def _extract_video_bytes(payload: dict) -> bytes:
    output_video = payload.get("output_video")
    if isinstance(output_video, dict) and output_video.get("data"):
        encoded = output_video["data"]
        mime_type = output_video.get("mime_type", "")
        if mime_type and not mime_type.startswith("video/"):
            raise RuntimeError(f"Gemini returned an unexpected video type: {mime_type}")
        return base64.b64decode(encoded, validate=True)
    for step in payload.get("steps") or []:
        if not isinstance(step, dict):
            continue
        for content in step.get("content") or []:
            if not isinstance(content, dict):
                continue
            mime_type = content.get("mime_type") or ""
            if content.get("type") == "video" or mime_type.startswith("video/"):
                return base64.b64decode(content.get("data") or "", validate=True)
    raise RuntimeError("Gemini completed without returning video data.")


def _request_gemini_video(
    prompt: str,
    duration_seconds: int,
    request_data: dict,
    reference: tuple[bytes, str] | None = None,
) -> bytes:
    content = []
    if reference:
        image_bytes, mime_type = reference
        content.append({
            "type": "image",
            "data": base64.b64encode(image_bytes).decode("ascii"),
            "mime_type": mime_type,
        })
    content.append({"type": "text", "text": prompt})

    request_ratio = str(request_data.get("aspect_ratio") or "16:9")
    provider_ratio = "9:16" if request_ratio == "9:16" or request_ratio == "4:5" else "16:9"
    quality = str(request_data.get("quality") or "sd")
    resolution = {
        "sd": "720p",
        "hd": "720p",
        "full-hd": "1080p",
        "hdr-style": "1080p",
    }.get(quality, "360p")
    body = {
        "model": settings.gemini_video_model,
        "input": content,
        "response_format": {
            "type": "video",
            "aspect_ratio": provider_ratio,
            "resolution": resolution,
            "duration": f"{duration_seconds}s",
        },
        "store": False,
    }
    with httpx.Client(
        timeout=httpx.Timeout(settings.hosted_generation_timeout_seconds, connect=15.0),
        trust_env=False,
    ) as client:
        response = client.post(
            _GEMINI_INTERACTIONS_URL,
            headers={"x-goog-api-key": settings.gemini_api_key.strip()},
            json=body,
        )
    if not response.is_success:
        raise RuntimeError(
            f"Gemini video request failed (HTTP {response.status_code}): {response.text[:1200]}"
        )
    payload = response.json()
    if payload.get("status") == "failed":
        error = payload.get("error") or {}
        raise RuntimeError(f"Gemini video generation failed: {error.get('message') or error}")
    video_bytes = _extract_video_bytes(payload)
    if not video_bytes:
        raise RuntimeError("Gemini returned an empty video.")
    return video_bytes


def _ffmpeg_executable() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            return ffmpeg
        raise RuntimeError("Video assembly requires imageio-ffmpeg or ffmpeg on PATH.")


def _extract_last_frame(ffmpeg: str, video_path: Path, image_path: Path) -> None:
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-sseof", "-0.1", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "2", str(image_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0 or not image_path.is_file():
        raise RuntimeError(f"Could not extract the previous clip's final frame: {result.stderr[-1200:]}")


def _target_video_dimensions(request_data: dict) -> tuple[int, int]:
    ratio_map = {
        "16:9": (16, 9),
        "9:16": (9, 16),
        "1:1": (1, 1),
        "4:5": (4, 5),
        "4:3": (4, 3),
    }
    ratio_width, ratio_height = ratio_map.get(
        str(request_data.get("aspect_ratio") or "16:9"), (16, 9),
    )
    long_edge = {
        "sd": 854,
        "hd": 1280,
        "full-hd": 1920,
        "hdr-style": 1920,
    }.get(str(request_data.get("quality") or "sd"), 854)
    if ratio_width >= ratio_height:
        width = long_edge
        height = round(long_edge * ratio_height / ratio_width)
    else:
        height = long_edge
        width = round(long_edge * ratio_width / ratio_height)
    width = max(320, min(1920, width))
    height = max(320, min(1920, height))
    return width - width % 2, height - height % 2


def _assemble_video(
    ffmpeg: str,
    output_dir: Path,
    segment_paths: list[Path],
    final_path: Path,
    request_data: dict,
    audio_path: Path | None,
    duration_seconds: int,
) -> None:
    width, height = _target_video_dimensions(request_data)
    concat_list = output_dir / "segments.txt"
    concat_list.write_text(
        "".join(f"file '{path.name}'\n" for path in segment_paths),
        encoding="utf-8",
    )
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "1", "-i", concat_list.name,
    ]
    if audio_path:
        command.extend(["-stream_loop", "-1", "-i", str(audio_path)])
    command.extend([
        "-map", "0:v:0",
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1",
        "-t", str(duration_seconds),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    ])
    if audio_path:
        command.extend(["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-shortest"])
    else:
        command.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"])
    command.append(str(final_path))
    result = subprocess.run(
        command,
        cwd=str(output_dir),
        capture_output=True,
        text=True,
        timeout=max(300, duration_seconds * 30),
    )
    if result.returncode != 0 or not final_path.is_file():
        raise RuntimeError(f"FFmpeg could not assemble the generated clips: {result.stderr[-1600:]}")


def _asset(job_id: str, filename: str, media_type: str) -> dict:
    return {
        "filename": filename,
        "media_type": media_type,
        "storage": "local",
        "relative_path": f"{job_id}/{filename}",
        "type": "generated",
    }


def _run_hosted_generation(job: dict, request_data: dict, provider: str) -> None:
    job_id = job["id"]
    output_dir = settings.absolute_generated_dir / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    update_job(job_id, status="running", progress=3, engine=provider, error=None)
    assets = []
    generation_mode = request_data.get("generation_mode") or (
        "text-to-image" if job["kind"] == "image" else "text-to-video"
    )
    try:
        if job["kind"] == "image":
            reference = None
            input_asset_id = request_data.get("input_asset_id")
            if input_asset_id:
                reference = _uploaded_image_path(input_asset_id).read_bytes()
            image_bytes = _openai_image(job["prompt"], request_data, reference)
            image_path = output_dir / "generated.png"
            image_path.write_bytes(image_bytes)
            assets.append(_asset(job_id, image_path.name, "images"))
            engine = "OpenAI Images"
            segment_count = 0
        else:
            input_asset_id = request_data.get("input_asset_id")
            video_reference: tuple[bytes, str] | None = None
            if input_asset_id:
                image_path = _uploaded_image_path(input_asset_id)
                mime_type = mimetypes.guess_type(image_path.name)[0] or "image/png"
                video_reference = (image_path.read_bytes(), mime_type)
            elif generation_mode == "text-to-image-and-video":
                if not settings.openai_api_key.strip():
                    raise RuntimeError("Text-to-Image + Video requires OPENAI_API_KEY to create its first-frame image.")
                image_bytes = _openai_image(job["prompt"], request_data)
                image_path = output_dir / "generated.png"
                image_path.write_bytes(image_bytes)
                assets.append(_asset(job_id, image_path.name, "images"))
                video_reference = (image_bytes, "image/png")
            elif generation_mode in {"image-to-video", "text-and-image-to-video"}:
                raise ValueError(f"{generation_mode} requires an uploaded reference image.")

            duration_seconds = int(request_data.get("duration_seconds") or 5)
            segment_durations = _video_segment_durations(duration_seconds)
            segment_count = len(segment_durations)
            audio_path = None
            audio_asset_id = request_data.get("audio_asset_id")
            if audio_asset_id:
                safe_audio_id = Path(str(audio_asset_id)).name
                if safe_audio_id != audio_asset_id:
                    raise ValueError("Invalid uploaded audio asset ID.")
                candidate = settings.absolute_upload_dir / safe_audio_id
                if not candidate.is_file() or candidate.suffix.lower() not in {
                    ".mp3", ".wav", ".m4a", ".ogg", ".flac",
                }:
                    raise ValueError("Uploaded audio track was not found or is unsupported.")
                audio_path = candidate

            ffmpeg = _ffmpeg_executable()
            final_video = output_dir / "animation.mp4"
            with tempfile.TemporaryDirectory(prefix="hosted-video-", dir=output_dir) as temp:
                temp_dir = Path(temp)
                segment_paths = []
                previous_frame_path: Path | None = None
                for index, segment_duration in enumerate(segment_durations):
                    if index and previous_frame_path:
                        video_reference = (
                            previous_frame_path.read_bytes(),
                            "image/jpeg",
                        )
                    segment_prompt = job["prompt"]
                    if segment_count > 1:
                        if index == 0:
                            segment_prompt += (
                                f"\nGenerate this as the opening scene, segment 1 of {segment_count}. "
                                "Establish the subject, setting, visual style, and story for later scenes."
                            )
                        else:
                            segment_prompt += (
                                f"\nContinue the same video as scene segment {index + 1} of {segment_count}. "
                                "Use the supplied image as the exact starting frame. Preserve the same "
                                "characters, clothing, setting, lighting, and visual style; continue the "
                                "action naturally without repeating the previous scene."
                            )
                    segment_path = temp_dir / f"segment-{index:03d}.mp4"
                    segment_path.write_bytes(_request_gemini_video(
                        segment_prompt,
                        segment_duration,
                        request_data,
                        video_reference,
                    ))
                    segment_paths.append(segment_path)
                    progress = 8 + int((index + 1) / segment_count * 78)
                    update_job(job_id, status="running", progress=progress)
                    if index + 1 < segment_count:
                        previous_frame_path = temp_dir / f"last-frame-{index:03d}.jpg"
                        _extract_last_frame(ffmpeg, segment_path, previous_frame_path)

                _assemble_video(
                    ffmpeg, temp_dir, segment_paths, final_video,
                    request_data, audio_path, duration_seconds,
                )
            assets.append(_asset(job_id, final_video.name, "videos"))
            engine = "OpenAI Images + Gemini Omni Video" if assets and any(
                item["media_type"] == "images" for item in assets
            ) else "Gemini Omni Video"

        note_parts = [
            "Generated with the configured hosted AI model; this is a new result for this job.",
            f"Requested format: {request_data.get('aspect_ratio') or '16:9'}, {request_data.get('quality') or 'sd'}.",
        ]
        if segment_count > 1:
            note_parts.append(
                f"The {request_data.get('duration_seconds')}s video used {segment_count} separately billed "
                "AI clips, joined in order. Scene continuity and transitions between clips are not guaranteed."
            )
        if request_data.get("quality") == "hdr-style":
            note_parts.append("HDR-style selects a high-resolution SDR render; it is not true HDR mastering.")
        if request_data.get("audio_asset_id") and job["kind"] != "image":
            note_parts.append("The uploaded soundtrack replaces generated audio in the final MP4.")

        update_job(
            job_id,
            status="completed",
            progress=100,
            engine=engine,
            result={
                "engine": engine,
                "assets": assets,
                "generation_mode": generation_mode,
                "platform": request_data.get("platform"),
                "aspect_ratio": request_data.get("aspect_ratio"),
                "quality": request_data.get("quality"),
                "duration_seconds": int(request_data.get("duration_seconds") or 5) if job["kind"] != "image" else None,
                "segments": segment_count,
                "output_format": "mp4" if job["kind"] != "image" else "png",
                "note": " ".join(note_parts),
            },
            error=None,
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=0,
            engine=provider,
            error=f"{type(exc).__name__}: {str(exc)[:1600]}",
        )
