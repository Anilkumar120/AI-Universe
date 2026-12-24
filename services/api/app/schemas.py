from pydantic import BaseModel, Field
from typing import Literal


class ChatHistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    mode: Literal["chat", "code"] = "chat"
    history: list[ChatHistoryTurn] = Field(default_factory=list, max_length=16)


class JobRequest(BaseModel):
    kind: Literal["image", "video", "cartoon", "audio", "edit"]
    prompt: str = Field(min_length=1, max_length=12000)
    negative_prompt: str = Field(default="", max_length=4000)
    width: int = Field(default=854, ge=256, le=1920)
    height: int = Field(default=480, ge=256, le=1920)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    input_asset_id: str | None = Field(default=None, max_length=200)
    audio_asset_id: str | None = Field(default=None, max_length=200)
    generation_mode: Literal["text-to-image", "image-to-image", "text-to-video", "image-to-video", "text-and-image-to-video", "text-to-image-and-video"] = "text-to-image"
    platform: Literal["general", "youtube", "youtube-shorts", "instagram-reels", "instagram-post", "facebook", "all-screens"] = "general"
    aspect_ratio: Literal["16:9", "9:16", "1:1", "4:5", "4:3"] = "16:9"
    quality: Literal["sd", "hd", "full-hd", "hdr-style"] = "sd"
    duration_seconds: int = Field(default=5, ge=1, le=600)
    fps: int = Field(default=8, ge=5, le=24)
    output_format: Literal["mp4"] = "mp4"


class ConversationCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=80)


class ConversationMessageCreate(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20000)
    mode: Literal["auto", "chat", "code", "image", "video", "cartoon", "3d"] = "chat"
    job_id: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=40)
    model: str | None = Field(default=None, max_length=200)
    reference_asset_id: str | None = Field(default=None, max_length=200)
    audio_asset_id: str | None = Field(default=None, max_length=200)


class ConversationMessageUpdate(BaseModel):
    content: str | None = Field(default=None, max_length=20000)
    status: str | None = Field(default=None, max_length=40)
    model: str | None = Field(default=None, max_length=200)
