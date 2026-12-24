# Super-Fast AI Agent v0.9.1 — Hosted AI Media Studio, Chat & Coding

This release provides a creator-focused image/video workspace with a unified conversation history.
Messages, image/video generation cards, code blocks, previews and downloads appear inline in the same conversation. Conversation history is stored by the self-hosted FastAPI backend in SQLite and survives browser refreshes and API restarts on a single server.

## Project layout

- `apps/web`: Next.js dashboard. Deploy this folder as the Vercel Root Directory.
- `services/api`: FastAPI backend on your own always-on server.
- `local-ai`: llama.cpp/Qwen model server, kept separate from Vercel.
- `workflows`: API-format ComfyUI workflows exported from your own ComfyUI installation.

The local LLM handles chat and coding prompts. Optional hosted providers support AI image creation (OpenAI) and video generation (Gemini), with ComfyUI workflows also supported. Without a hosted provider or ComfyUI workflow, media generation requires `CPU_GENERATION_ENABLED=true`; this low-fidelity procedural renderer is disabled by default and is not diffusion-quality image generation or full character animation.

## Local Windows setup

Install the API dependencies (including optional CPU-preview support) once:

```powershell
cd D:\super-fast-ai-agent
.\scripts\setup-cpu.ps1
```

The optional CPU preview renderer does not require Qwen or ComfyUI. Qwen (port 8080) is optional and is needed only for local text chat/coding responses. ComfyUI (port 8188) is optional. CPU preview generation is off by default; enable it only if you explicitly want procedural artwork and 2.5D motion. Start the API:

```powershell
cd D:\super-fast-ai-agent\services\api
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the web app in another terminal:

```powershell
cd D:\super-fast-ai-agent\apps\web
npm install
npm run dev
```

Open `http://localhost:3000`. Ensure `apps/web/.env.local` contains `AGENT_API_URL=http://127.0.0.1:8000` (and `AGENT_API_TOKEN` only if the backend has `API_AUTH_TOKEN` configured). Restart Next.js after editing the file.

## Chat history

The web app calls the backend through `apps/web/app/api/backend/[...path]/route.ts`, a same-origin Next.js route proxy. The proxy forwards `/api/backend/<path>` to `<AGENT_API_URL>/api/<path>`, keeps `AGENT_API_TOKEN` server-side, supports GET/POST/PATCH/DELETE, and streams media downloads while preserving HTTP Range headers. This route is required; without it, the dashboard displays `Not Found` when loading history/status. Conversations and messages are stored in the backend database. The history is shared between browsers that connect to the same API instance. This starter has no user-account isolation; add authenticated user identities and per-user conversation ownership before opening it to multiple public users.

Without `DATABASE_URL`, the API uses `DATA_DIR/agent-jobs.sqlite3` (SQLite). When `DATABASE_URL` is set, the API uses PostgreSQL. For Vercel, connect a hosted PostgreSQL integration such as Neon to the **FastAPI backend project** and use its `DATABASE_URL`; do not copy the local `localhost:5432` URL into Vercel or put database credentials in the frontend project. PostgreSQL persists conversation/job records only: uploads and generated files still use local disk and need persistent/object storage before serverless media use.

## Coding mode

Choose **Coding** in the composer or ask to write/debug code. The backend sends the local model a coding-oriented system instruction and recent conversation turns. Output fenced code blocks are rendered with a Copy code control. Code quality and context length depend on the selected local model; the bundled local model in this setup is Qwen3-4B Q4_K_M (`qwen3-4b-local`). On an 8 GB PC it can be slow and may compete with the renderer for memory.

## Image and video generation

Set in the API server `.env`:

```env
COMFYUI_BASE_URL=http://127.0.0.1:8188
COMFYUI_IMAGE_WORKFLOW=workflows/image-api.json
COMFYUI_VIDEO_WORKFLOW=workflows/video-api.json
COMFYUI_CARTOON_WORKFLOW=workflows/cartoon-api.json
```

Export workflows from ComfyUI in **API format**. In relevant node inputs use `{{PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`, `{{WIDTH}}`, and `{{HEIGHT}}`. For a Load Image node, use `{{IMAGE_NAME}}` as its image input. The workflow must save outputs to ComfyUI history using the appropriate Save Image or video output node.

ComfyUI receives jobs at `/prompt`; the API polls `/history/{prompt_id}` and serves image/video files from `/view`. In the chat UI, queued/running jobs stay in the assistant conversation message. When completed, images show inline previews and videos show a browser player. Download links request an attachment response from the API. A job is never marked complete by the UI without a completed ComfyUI result.

An image/video job that remains queued means the ComfyUI server accepted the workflow; it does not prove a compatible model/workflow is available or that a GPU worker has started. Check ComfyUI's queue and console if a job never moves to running/completed.

## Hosted high-quality image and video generation

For prompt-generated images and AI video without a local GPU, configure provider keys on the FastAPI server (the project-root `.env` or the backend host's secret environment):

```env
OPENAI_API_KEY=<your OpenAI API key>
OPENAI_IMAGE_MODEL=gpt-image-2.6-sunburst
GEMINI_API_KEY=<your Google AI API key>
GEMINI_VIDEO_MODEL=gemini-omni-1.2-flash
```

Keep both keys only on the backend. Do not put them in the Next.js/Vercel environment or expose them as `NEXT_PUBLIC_*`. Vercel hosts the web app and proxies requests to the persistent FastAPI backend; configure `AGENT_API_URL` and `AGENT_API_TOKEN` on Vercel as described in the deployment section.

OpenAI generates PNG images and image edits at the selected aspect ratio/quality. Gemini Omni generates AI video with reference-image support; its API creates clips up to 15 seconds. Longer 30-second–5-minute requests are split into multiple paid generations, linked using the preceding clip's last frame, and stitched locally with FFmpeg. Scene continuity is not guaranteed, and each clip may incur a separate charge. The browser asks for confirmation before submitting long AI-video jobs. Gemini's native video aspect ratios are 16:9 and 9:16; other selected ratios are cropped to the requested format during final assembly.

Prompts and attached reference images are sent to the configured providers. Provider accounts, API access, region availability, model access, and billing must be set up separately. OpenAI's video-generation API is not used; the Sora Videos API was retired in September 2026. If a hosted key is not configured for a mode, the API uses a matching ComfyUI workflow. The limited procedural CPU renderer is used only when explicitly enabled.

## Optional CPU procedural preview mode (no GPU required)

CPU mode is disabled by default because it draws procedural artwork and animates it with 2.5D camera motion rather than generating neural media. To opt in:

```env
CPU_GENERATION_ENABLED=true
COMFYUI_BASE_URL=
```

The CPU renderer in v0.9.0:
- Selects procedural subject presets for Hanuman Ji, a generic person/robot, and simple lion/tiger/elephant/dog/cat characters.
- Changes environment (temple, forest/jungle, ocean, city, desert, space, mountains/snow), time-of-day lighting, selected colors, particles, and requested camera effects using recognized prompt keywords in English and common Hinglish words.
- For an uploaded reference image, uses the uploaded file itself as the source image and applies only deterministic effects such as cinematic contrast, sepia, monochrome, cartoon posterization, color grade and vignette. Video/Cartoon jobs animate that same source with pan/zoom and requested VFX overlays.
- Adds the uploaded image as a visible reference-texture panel in the browser 3D scene. It is not converted into a rigged 3D mesh or semantically re-created as a different object.
- Creates prompt-directed PNG stills and configurable H.264 MP4 videos up to 10 minutes, with platform/aspect-ratio/quality/FPS options, optional uploaded soundtrack muxing, inline preview and download links. CPU jobs run in one serialized background worker.

This is deterministic procedural artwork and 2.5D motion, not a neural diffusion model, photorealistic image generator, full 3D character rig, image-to-3D reconstruction, advanced lip-sync, or neural text-to-video engine. It is prompt-responsive only for the listed presets and recognized details; it cannot faithfully invent every arbitrary object or obey every natural-language nuance. The 8 GB Intel HD 530 PC can run these small outputs slowly. Hosting providers may impose CPU-time, memory and file-storage quotas.

Install the CPU dependencies in the API virtual environment:

```powershell
cd D:\super-fast-ai-agent\services\api
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the local AI model (if you use Qwen) and then start the backend. CPU media generation itself does not require Qwen, ComfyUI, Redis or a GPU:

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Generated files are written under `data/generated/<job-id>/` and streamed by the authenticated `/api/jobs/{job_id}/assets/{asset_index}` endpoint. Back up the `data` directory.

For cPanel, use this mode only if the hosting plan supports Python App/Passenger, pip wheels for Pillow and imageio-ffmpeg, writable persistent storage, enough execution time, and sufficient CPU quota. Vercel should host the Next.js frontend; do not run long video rendering inside Vercel Functions. A public production deployment needs a public HTTPS backend URL, private API token, user authentication, per-user data isolation and storage quotas.

## Prompt and uploaded-reference behavior (v0.9.0)

The CPU renderer does not reuse a bundled sample image. It draws output at job time from prompt-selected vector/shape presets and records the actual uploaded asset ID. For an uploaded image, Image jobs preserve that image as the source and apply only requested deterministic filters; Video/Cartoon jobs animate the same source with camera movement and overlays. For 3D + VFX, the uploaded image is displayed as a textured panel alongside the procedural 3D subject. A flat uploaded photo is not converted into a fully rigged 3D character.

Recognized CPU prompt controls include subject presets (Hanuman, robot/person, lion, tiger, elephant, dog, cat), common environments (temple, forest/jungle, ocean/beach, city, desert, space, mountain/snow), selected dhoti/skin/aura colors, cinematic contrast, poster text when explicitly requested, petals/snow/embers/rain/light beams/lightning, and zoom/pan. The renderer cannot make arbitrary unseen subjects or photorealistic imagery from a text prompt. For full ChatGPT-quality neural image generation and cinematic text/image-to-video, a capable inference GPU and compatible self-hosted models are still required.

## Vercel deployment

1. Push the repository to GitHub.
2. Create a Vercel project with Root Directory `apps/web`.
3. Build command: `npm run build`. Use Node.js 22.x or newer (minimum 20.9).
4. Set server-only Vercel environment variables:
   - `AGENT_API_URL=https://YOUR-API-DOMAIN.example.com`
   - `AGENT_API_TOKEN=<long random token matching API_AUTH_TOKEN>`
   - These are server-side environment variables; do not prefix them with `NEXT_PUBLIC_`.
5. On the API server set `APP_ENV=production` and `API_AUTH_TOKEN` to the same value.
6. Put FastAPI behind HTTPS and a firewall or secure tunnel. Do not publicly expose ports 8080 (LLM), 8188 (ComfyUI), Redis or the database.
7. Redeploy Vercel after changing environment variables.

Do not point `AGENT_API_URL` to localhost in production. Vercel Functions cannot access your home computer's localhost. Your API host must be reachable from Vercel over HTTPS.

The FastAPI code can also be deployed as a separate Vercel Python project with Root Directory `services/api`; set `DATABASE_URL` from a Neon integration on that project. This connects the API database, but does not make local model servers or local upload/generated-file paths persistent. The current in-process CPU/FFmpeg and hosted-generation workers are not a production serverless media queue; keep image/video generation disabled until durable storage/jobs and user authentication are configured.

## Uploads and downloads

The web proxy limits request bodies to 4 MB to remain within serverless request constraints. Use this route for small reference images. For large source videos, add a direct, authenticated upload to storage/API rather than sending the file through Vercel. Generated media downloads are streamed from the self-hosted API; for large production videos use object storage/CDN with signed URLs to avoid routing every download through a serverless function.

## Safety and production notes

- The example has a single shared API token and SQLite storage, not a finished public multi-user SaaS authentication system.
- Add per-user access controls, rate limits, quota controls, malware/file validation and audit logging before public launch.
- Keep `.env`, `.env.local`, SQLite databases, uploads, model weights and generated outputs out of Git.
- Review model and workflow licenses before commercial use.


## Browser 3D + VFX mode (v0.9.0)

The 3D + VFX mode uses Three.js/WebGL 2 inside the visitor's browser. Prompt-recognized subject presets (Hanuman Ji, basic animals, robot/person), environment (temple, forest, ocean, city, desert, space, snow/mountains), color/clothing/aura choices, camera framing/motion and VFX (light beams, fire, lightning, smoke, particles) change the scene. It does not use one fixed output image. The user can render a WebM clip up to 60 seconds, preview it inline, and save it to the conversation history through the private FastAPI upload endpoint. A browser 3D clip is WebM; the standard CPU video generation modes produce MP4.

- No remote NVIDIA GPU server or ComfyUI is required for this browser-generated 3D demo.
- Rendering uses the visitor device's WebGL 2 graphics implementation (integrated graphics where available); Intel HD 530 is a low-performance target. The default SD/low-FPS option is recommended; HD/FHD and long captures can be very slow and may exceed the 4 MB upload proxy limit.
- This is a procedural stylized 3D scene, not generative AI text-to-3D, neural video generation, photorealistic rendering, or a fully rigged animated 3D model.
- Chrome/Edge with WebGL 2 and MediaRecorder support is recommended. If WebGL 2 is disabled or the driver cannot create a context, the interface reports the limitation instead of pretending the video was rendered.
- An uploaded reference image is shown in the chat and placed on a 3D texture panel inside the scene. The exact upload is preserved; CPU mode does not reconstruct it as a new 3D mesh or character rig.
- Uploaded WebM files are stored under the API upload directory and can be previewed/downloaded through authenticated `/api/uploads/{file_id}`. Keep that directory on persistent storage in production.

Install frontend dependencies after updating:

```powershell
cd apps\web
npm install
npm run dev
```



## v0.8.4 TypeScript fixes

- Removed unsupported `emissive` property from the lightning `MeshBasicMaterial`.
- Added the missing `cameraStartZ` value from the selected camera position.
- Kept the asynchronously loaded reference texture in a mutable typed holder so cleanup can safely dispose it without TypeScript narrowing to `never`.


## v0.8.4 ThreeDVFXStudio TypeScript fixes

This release fixes the three TypeScript errors reported during `npm run build`:

- Lightning uses `MeshBasicMaterial` with its supported `color` property (the unsupported `emissive` property was removed).
- `cameraStartZ` is captured from the selected camera position before the scene render loop uses it.
- The reference texture is stored in a typed mutable holder so the asynchronously loaded texture can be safely disposed during scene cleanup without TypeScript narrowing the property to `never`.

After extracting this release, run `npm install`, `npx tsc --noEmit`, and `npm run build` from `apps/web`. If an older Next.js dev process is running, stop it with Ctrl+C before restarting.


## v0.9.0 Media Studio controls

The composer now supports these explicit workflows:

- Text to Image (PNG)
- Image to Image (uses the uploaded image as its source and applies requested CPU style/color effects)
- Text to Video (procedural poster + MP4 motion clip)
- Image to Video (uses the uploaded image as the MP4 source frame)
- Text + Image to Video (prompt-directed movement/effects applied to the uploaded source image)
- Text to Image + Video (creates a procedural still image and an MP4 clip from it)

Video settings include platform presets (YouTube, YouTube Shorts, Instagram Reels, Instagram Post, Facebook and a square all-screen-safe composition), aspect ratios 16:9 / 9:16 / 1:1 / 4:5 / 4:3, SD / HD 720p / Full HD 1080p options, HDR-style SDR color grade, 5 seconds / 15 seconds / 30 seconds / 60 seconds / 5 minutes / 10 minutes, 5 / 8 / 12 / 24 FPS, and MP4 output. The all-screen preset produces one square composition; it does not create multiple platform variants in one render.

An optional MP3/WAV/M4A/OGG/FLAC audio attachment is muxed into the MP4 soundtrack when FFmpeg supports the input codec. Audio is supplied by the user; this CPU version does not synthesize speech/music. The frontend proxy currently limits individual uploads to about 3.8 MB, so use a compressed soundtrack.

CPU video jobs now enter the persistent job store as queued and render on a single background worker. This keeps the request from being held open while a longer render runs. Progress is polled by the chat UI. A single CPU worker intentionally serializes jobs to avoid exhausting memory on low-RAM PCs.

**Hardware limits:** 5–10 minute MP4, HD/FHD and 24 FPS options are exposed, but they can take a very long time on an i3/8 GB PC and may exceed shared cPanel CPU/time quotas. Start with SD, 8 FPS and 5–15 seconds. The HDR-style option is a richer SDR grade, not true 10-bit HDR mastering. MP4 is H.264 SDR (yuv420p). This is procedural graphics/2.5D motion, not neural photorealistic text-to-video, true AI image editing, full rigged 3D animation, or generated dialogue.


For current controls and long-form media limits, see the v0.9.0 Media Studio section above.


## Media Studio v0.9.0 quick reference

The composer supports Text-to-Image, Image-to-Image, Text-to-Video, Image-to-Video, Text+Image-to-Video and Text-to-Image+Video. It includes YouTube, Shorts, Instagram Reels/Post, Facebook and all-screen safe-area presets; aspect ratios 16:9, 9:16, 1:1, 4:5 and 4:3; SD, HD 720p, Full HD 1080p and HDR-style SDR grading; 5s, 15s, 30s, 60s, 5-minute and 10-minute MP4 options; 5/8/12/24 FPS; and user-supplied audio tracks. See [`docs/MEDIA-STUDIO-V0.9.md`](docs/MEDIA-STUDIO-V0.9.md) for the exact workflow and limitations.

The regular CPU MP4 path supports uploaded soundtrack muxing. The browser Three.js 3D + VFX path records WebM up to 60 seconds and currently does not include audio muxing. “HDR-style” is an SDR color grade, not true HDR.


## v0.9.1 image-upload compatibility

Reference uploads now accept PNG, JPG/JPEG/JFIF, WEBP, BMP, GIF (first frame), TIFF and ICO. The API validates and normalizes accepted raster images to PNG before storing them, so image-to-image, image-to-video and browser 3D reference flows consume one predictable format. HEIC/HEIF and AVIF are exposed in the chooser but require optional Pillow decoders (`pillow-heif` or `pillow-avif-plugin`); otherwise the API returns a specific conversion hint. SVG is intentionally not accepted as an image upload.
#   A I - U n i v e r s e  
 