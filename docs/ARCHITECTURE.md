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

## Google sign-in and account isolation

The Next.js app performs Google OAuth with state and nonce validation, verifies Google's signed ID token, and issues an HTTP-only eight-hour session cookie. The browser never supplies a trusted user ID: the web proxy validates the session and signs a short-lived user identity for FastAPI using `AUTH_SHARED_SECRET`. Configure the exact same random secret in the frontend and API Vercel projects. FastAPI checks the service bearer token and signed user identity; conversation history, jobs and uploaded-file access are owner-scoped in PostgreSQL. Chat and coding have no per-account daily request cap; availability depends on the configured model server and its resources.

For local development, set `LOCAL_DEV_AUTH=true` and `NEXT_PUBLIC_LOCAL_DEV_AUTH=true` in `apps/web/.env.local`. The “Continue locally” session route is available only in development mode, requires a same-origin request, and is not enabled in production. Set a random `AUTH_SESSION_SECRET` in `apps/web/.env.local` and use the same random `AUTH_SHARED_SECRET` in both the root `.env` and `apps/web/.env.local`. Start `scripts/start-local.ps1` in one PowerShell window; in a second, run `Set-Location apps/web` and `npm run dev -- --hostname 127.0.0.1`. Open `http://localhost:3000` and choose **Continue locally**.

Configure these production variables:

- Frontend Vercel project: `APP_URL=https://ai-universe-zeta.vercel.app`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `AUTH_SESSION_SECRET` (at least 32 random bytes), and `AUTH_SHARED_SECRET`.
- API Vercel project: the same `AUTH_SHARED_SECRET`, plus `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, and (when required) `LOCAL_LLM_API_KEY`. Keep the existing `API_AUTH_TOKEN`, `AGENT_API_URL`, `AGENT_API_TOKEN`, and database variables.
- In Google Cloud OAuth settings, add `https://ai-universe-zeta.vercel.app/api/auth/google/callback` as an authorized redirect URI. Never paste OAuth credentials into chat or client-side variables.

To connect a local language model, use a protected HTTPS tunnel with an authentication key configured on both the tunnel and model server. On Windows, `scripts/start-local.ps1` reads `LOCAL_LLM_API_KEY` from the project `.env`, stores it in a user-profile file restricted to the current user, SYSTEM, and local administrators, and starts llama.cpp with API-key authentication. Set FastAPI's `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, and matching `LOCAL_LLM_API_KEY` in the API deployment environment. A `.env` file on the developer PC does not configure a remote API deployment; the model URL must be reachable from the API server, and the local machine and model server must remain online. Do not expose port 8080 directly or use a public tunnel before verifying API-key protection.

Hosted provider keys belong only in the FastAPI server environment. OpenAI image requests use the Images API; Gemini video requests use the Interactions API and are saved to the backend's generated-assets directory. Gemini video clips are at most 15 seconds per provider request; longer jobs use multiple separately billed generations and FFmpeg assembly.


## CPU renderer fallback
When `COMFYUI_BASE_URL` is blank and `CPU_GENERATION_ENABLED=true`, FastAPI uses a built-in Pillow/FFmpeg renderer. Image jobs produce a prompt-responsive procedural PNG or apply deterministic filters to the uploaded source image. Video/cartoon jobs produce a PNG poster and configurable MP4 (up to 600 seconds) from either a prompt preset or the same uploaded source image; optional uploaded audio is muxed into the MP4 soundtrack. Assets are stored under `DATA_DIR/generated/<job-id>` and served through the authenticated job-asset route with byte-range support. This engine creates procedural cartoon art and 2.5D camera motion; it is intentionally not described as neural diffusion or full 3D animation.


## Browser 3D + VFX

The 3D + VFX mode is client-rendered with Three.js/WebGL 2. It does not call ComfyUI or a hosted image/video API. Prompt-recognized subjects, scene environments, selected colors, camera framing/movement and VFX alter a low-poly scene; MediaRecorder encodes a WebM clip up to 60 seconds. The regular CPU video pipeline outputs MP4 up to 10 minutes. An uploaded reference image is displayed as a texture panel beside the 3D scene; it is not reconstructed into a rigged 3D mesh. The clip is uploaded to FastAPI `/api/uploads`, referenced by a marker in the conversation message, and served from `/api/uploads/{file_id}` with byte-range support for video playback. Production deployments must use persistent upload storage and authenticated HTTPS. This is procedural 3D, not AI-generated 3D assets or photorealistic neural video.


## Prompt/reference limitations

The CPU fallback draws procedural presets selected by prompt keywords; it is not neural text-to-image or text-to-video. Uploaded images are used as the actual source for deterministic image filters and short 2.5D video motion. In browser 3D mode, the upload is shown as a reference texture panel. Arbitrary semantic image-to-image transformations and full cinematic generative 3D require a self-hosted inference model on capable GPU hardware.
