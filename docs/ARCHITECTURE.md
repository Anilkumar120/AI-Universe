# Hybrid architecture

```text
Browser
  |
  v
Next.js dashboard on Vercel
  |
  | same-origin Route Handler proxy; server-side bearer token
  v
FastAPI on your own HTTPS API server
  |---- SQLite locally, or PostgreSQL via DATABASE_URL: conversations, messages, jobs, generation history
  |---- Local LLM endpoint (llama.cpp)
  |---- ComfyUI adapter: prompt submit, history polling, output proxy
  |---- OpenAI Images API: hosted image generation/editing (optional)
  |---- Gemini Omni Interactions API: hosted video generation (optional)
  |
  v
Private GPU server / worker network
  |---- Image workflow
  |---- Video workflow
  |---- Cartoon workflow
  |---- Blender + FFmpeg post-production (next stage)
```

Vercel hosts the dashboard and a small JSON/server-side proxy. The FastAPI service can be deployed as a separate Vercel Python project, with a Neon-provided `DATABASE_URL` for persistent conversation/job rows. The Next.js frontend project does not consume that database variable. Do not use a local `localhost` database URL in Vercel. The current API still writes uploads and generated assets to local disk and uses in-process background workers; database connection alone does not make media storage or rendering serverless-safe. The self-hosted API reaches ComfyUI through a private network. The browser never receives the backend bearer token. Uploads larger than the Vercel function body limit should use secured direct-to-storage uploads.

Hosted provider keys belong only in the FastAPI server environment. OpenAI image requests use the Images API; Gemini video requests use the Interactions API and are saved to the backend's generated-assets directory. Gemini video clips are at most 15 seconds per provider request; longer jobs use multiple separately billed generations and FFmpeg assembly.


## CPU renderer fallback
When `COMFYUI_BASE_URL` is blank and `CPU_GENERATION_ENABLED=true`, FastAPI uses a built-in Pillow/FFmpeg renderer. Image jobs produce a prompt-responsive procedural PNG or apply deterministic filters to the uploaded source image. Video/cartoon jobs produce a PNG poster and configurable MP4 (up to 600 seconds) from either a prompt preset or the same uploaded source image; optional uploaded audio is muxed into the MP4 soundtrack. Assets are stored under `DATA_DIR/generated/<job-id>` and served through the authenticated job-asset route with byte-range support. This engine creates procedural cartoon art and 2.5D camera motion; it is intentionally not described as neural diffusion or full 3D animation.


## Browser 3D + VFX

The 3D + VFX mode is client-rendered with Three.js/WebGL 2. It does not call ComfyUI or a hosted image/video API. Prompt-recognized subjects, scene environments, selected colors, camera framing/movement and VFX alter a low-poly scene; MediaRecorder encodes a WebM clip up to 60 seconds. The regular CPU video pipeline outputs MP4 up to 10 minutes. An uploaded reference image is displayed as a texture panel beside the 3D scene; it is not reconstructed into a rigged 3D mesh. The clip is uploaded to FastAPI `/api/uploads`, referenced by a marker in the conversation message, and served from `/api/uploads/{file_id}` with byte-range support for video playback. Production deployments must use persistent upload storage and authenticated HTTPS. This is procedural 3D, not AI-generated 3D assets or photorealistic neural video.


## Prompt/reference limitations

The CPU fallback draws procedural presets selected by prompt keywords; it is not neural text-to-image or text-to-video. Uploaded images are used as the actual source for deterministic image filters and short 2.5D video motion. In browser 3D mode, the upload is shown as a reference texture panel. Arbitrary semantic image-to-image transformations and full cinematic generative 3D require a self-hosted inference model on capable GPU hardware.
