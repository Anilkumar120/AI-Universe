# cPanel deployment notes (CPU mode)

This project can run the CPU procedural media renderer on cPanel only when the hosting plan provides a Python App (Passenger), persistent writable disk, enough RAM/CPU execution quota, and pip installation of the API requirements.

## cPanel Python App settings

- Python version: 3.11+ (3.13 recommended if the host supports it)
- Application root: the uploaded project folder `super-fast-ai-agent/services/api`
- Startup file: `passenger_wsgi.py`
- Entry point: `application`
- Install requirements: `services/api/requirements.txt`
- The `a2wsgi` package adapts the FastAPI ASGI application for Passenger's WSGI interface.

The project root `.env` must remain at the project root (one level above `services`). Set environment variables in cPanel's Python App UI if the host does not permit reading that file. Keep `API_AUTH_TOKEN` private. `DATA_DIR` must point to a persistent writable directory; the app writes generated assets below `DATA_DIR/generated` and uploads below `UPLOAD_DIR`.

## CPU engine

Set:

```env
CPU_GENERATION_ENABLED=true
COMFYUI_BASE_URL=
DATA_DIR=data
UPLOAD_DIR=data/uploads
```

Do not set a ComfyUI URL when no ComfyUI service exists. If a ComfyUI URL/workflow is configured and working, the API uses it for that configured mode; otherwise the CPU procedural renderer is used.

The CPU renderer creates PNG illustrations and configurable MP4 videos up to 10 minutes, with optional user-supplied audio muxing and single-worker background rendering. It is not diffusion-based photorealistic image generation, full 3D character animation, lip-sync, or long-form neural text-to-video. Hosting CPU quotas and request timeouts may make even short rendering jobs unsuitable on some shared cPanel plans. Test a single image and short MP4 before public launch.


## Browser 3D + VFX mode

The 3D + VFX scene is rendered in the end user's browser using Three.js/WebGL 2; the cPanel server does not need an NVIDIA GPU for this mode. The browser records a short WebM clip with MediaRecorder and uploads it to the API. Ensure the Python app has persistent writable upload storage and allows WebM files. Video preview uses HTTP byte-range responses from `/api/uploads/{file_id}`. WebGL 2 support and MediaRecorder availability are required in the visitor's browser. This is a procedural low-poly scene with effects, not AI text-to-3D or neural video generation.

The browser 3D demo uses a low-power scene with SD recommended for integrated graphics such as Intel HD 530; WebM recording is capped at 60 seconds because uploads pass through the deployment proxy. Actual frame rate depends on the user's graphics driver and browser. If WebGL 2 is unavailable, the 3D mode reports an explicit error rather than returning a fake completed result.

## Vercel frontend

Deploy only `apps/web` to Vercel (Root Directory: `apps/web`). Add server-side environment variables:

- `AGENT_API_URL=https://your-cpanel-domain.example.com/<python-app-mount-path>`
- `AGENT_API_TOKEN=<same value as API_AUTH_TOKEN>`
- `APP_URL=https://your-frontend-domain.example.com`
- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` from your Google OAuth client
- `AUTH_SESSION_SECRET` (at least 32 random bytes)
- `AUTH_SHARED_SECRET` (the same value configured in the API environment)

The value must be the public HTTPS URL where the cPanel Python app is mounted. Do not use `127.0.0.1` or `localhost` in Vercel settings. Redeploy after changing environment variables.

On the API host, configure the same `AUTH_SHARED_SECRET`. Register `https://your-frontend-domain.example.com/api/auth/google/callback` as an authorized Google OAuth redirect URI.

For multi-user access, configure Google OAuth on the frontend and the same random `AUTH_SHARED_SECRET` in the frontend and API environments. Also set `AUTH_SESSION_SECRET` (at least 32 random bytes) on the frontend and add the exact frontend callback URL to the Google OAuth client. The app verifies the user session at the Next.js proxy and scopes conversations, jobs, uploads and generated asset routes to that account. Chat and coding requests have no daily request cap; availability depends on the configured model server and its resources. The frontend keeps the API bearer token server-side.

To enable local-model chat, set `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, and (when required) `LOCAL_LLM_API_KEY` in the **API host's** Python App environment, then restart the app. A `.env` file on your PC does not configure cPanel or Vercel. The model endpoint must be reachable from the API host over a protected connection; `127.0.0.1` only works when the model runs on the same host.

For a Vercel-hosted FastAPI option, create a separate Vercel project from the same GitHub repository with Root Directory `services/api`. Connect a PostgreSQL integration such as Neon to that API project and let it provide `DATABASE_URL`; the API uses SQLite only when `DATABASE_URL` is empty. The frontend Vercel project still needs the API project's HTTPS URL and matching bearer token. Do not use the local Docker URL (`localhost:5432`) in Vercel. Uploads/generated assets remain local and background rendering is in-process, so this database setup does not by itself enable persistent serverless media generation.


## v0.9.0 Media duration, audio and quality options

The CPU renderer supports MP4 duration choices up to 10 minutes and user-provided soundtrack muxing. Rendering runs in one in-process background worker and serializes jobs. Shared hosting may terminate long-running application processes or enforce CPU quotas; therefore, 5–10 minute HD renders are not guaranteed on shared cPanel. Test 5–15 seconds at SD first. HDR-style is only an SDR color grade. The single square all-screen preset is one composition, not a batch of platform-specific exports.


## v0.9.1 supported image uploads

The API accepts PNG, JPG/JPEG/JFIF, WEBP, BMP, GIF (first frame), TIFF and ICO reference images and normalizes each to PNG before storage. Optional HEIC/HEIF support requires `pip install pillow-heif`; optional AVIF support requires `pip install pillow-avif-plugin`. Restart the cPanel Python application after installing optional decoders or deploying the updated code. The frontend upload proxy still enforces a 3.8 MB limit to stay below common serverless body-size limits.
