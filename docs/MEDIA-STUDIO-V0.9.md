# Media Studio v0.9.1

This release supports hosted AI models for image and video generation, self-hosted ComfyUI workflows, and an optional procedural CPU preview renderer.

CPU generation is disabled by default. It runs only when `CPU_GENERATION_ENABLED=true`, no hosted provider is configured for that mode, and `COMFYUI_BASE_URL` is blank. If no real generation engine is configured, the API reports a setup error instead of returning a procedural image or zoom/pan clip as AI media.

## Supported creation modes

| Mode | Inputs | CPU output |
|---|---|---|
| Text to Image | Prompt | PNG illustration |
| Image to Image | Prompt + optional uploaded image | Edits the uploaded source; without an image, falls back to prompt-only image generation |
| Text to Video | Prompt | Poster PNG + H.264 MP4 |
| Image to Video | Prompt + optional uploaded image | Uses the uploaded image as the source frame when supplied; otherwise creates from text |
| Text + Image to Video | Prompt + optional uploaded image | Uses the uploaded image as the source frame when supplied; otherwise creates from text |
| Text to Image + Video | Prompt | Prompt-directed poster PNG + H.264 MP4 |
| 3D + VFX (browser) | Prompt + optional reference image | Three.js browser scene; WebM capture up to 60 seconds |

Reference images are uploaded to the backend first. The CPU image/video renderer opens that exact uploaded file. The browser 3D mode shows the uploaded image as a reference texture panel; it does not reconstruct a photo into a fully rigged 3D character.

In Auto mode, describe the result in the prompt: explicit video requests create video, image requests create images, and other creative descriptions default to image creation. You can also choose Image or Video directly. Attaching an image is optional; it is used only for the current edit/animation request and is not reused from older chat messages. Video is generated from text or an optional reference image; the composer does not accept uploaded video files. Use the Mic button for browser speech-to-text, then review or edit the transcript before sending.

## Hosted AI quality mode

Set `OPENAI_API_KEY` and `GEMINI_API_KEY` only on the FastAPI backend to use OpenAI image generation/editing and Gemini Omni video generation. Configured hosted providers take priority for their media modes; ComfyUI workflows handle other configured modes. CPU procedural rendering is disabled by default and used only when explicitly enabled, no hosted provider is configured, and ComfyUI is not configured.

OpenAI returns a new PNG for each image job and supports the selected image aspect ratio. Gemini video accepts 3–15 seconds per generated clip, a reference image, and 16:9 or 9:16 source framing. The backend crops/resizes the final MP4 to the selected platform ratio. Requests over 15 seconds are split into scenes no longer than 15 seconds, with the previous scene's final frame used as the next reference, then joined with FFmpeg. Scene continuity is not guaranteed. A 5-minute generation makes 20 separate video requests; each request can incur a provider charge. The UI shows the number of clips and asks for confirmation before submitting long jobs.

For Vercel deployment, keep provider keys on the FastAPI server, not in Next.js/Vercel client variables. See the hosted-generation setup in the project README. OpenAI's video API is retired; Google Gemini Omni is used for AI video instead.

## Platform and output controls

- Platform presets: General/custom, YouTube, YouTube Shorts, Instagram Reels, Instagram Post, Facebook, All-screen safe layout.
- Aspect ratios: 16:9, 9:16, 1:1, 4:5 and 4:3.
- Quality presets: SD, HD 720p, Full HD 1080p, HDR-style color grade.
- Video duration: 5s, 15s, 30s, 60s, 5 minutes and 10 minutes in the normal CPU MP4 pipeline.
- Frame rate: 5, 8, 12 or 24 FPS. To reduce CPU load, the backend may cap high-resolution output at 8 FPS; the completed job reports the actual FPS.
- Standard CPU video files are H.264 MP4, yuv420p, with fast-start metadata for browser playback.
- Audio: attach a user-provided MP3, WAV, M4A, OGG or FLAC soundtrack. The backend loops the soundtrack as needed and muxes AAC audio into the MP4. This release does not generate speech/music by itself.
- HDR-style is a stronger SDR color grade. It is not true 10-bit HDR or HDR metadata output.
- All-screen safe layout creates one square composition suitable as a general safe-area source; it does not render a separate file for every platform in one job.

## Rendering implementation and limitations

The CPU image renderer uses Pillow and prompt-recognized vector/shape presets. Image-to-image preserves the uploaded source and applies deterministic filters. The CPU video renderer animates a still image with camera pan/zoom and VFX overlays (particles, petals, rain, snow, light beams, lightning and glow) before encoding MP4 with FFmpeg.

The 3D + VFX studio uses Three.js/WebGL in the browser and produces WebM clips (maximum 60 seconds). It is procedural low-poly 3D, not neural text-to-3D, not a full character rig and not an MP4 export. Audio muxing is available in the regular CPU MP4 video modes, not in browser 3D WebM recording.

This is not a diffusion image model or neural text-to-video model. It cannot faithfully create every arbitrary subject or follow every nuance like a large generative image/video model. Qwen3 is a text model and does not convert text into images/videos.

## Performance and hosting

- CPU generation uses a single in-process worker to serialize renders and keep the API request responsive.
- 5–10 minute, HD/Full-HD or 24 FPS jobs can take a long time on an Intel i3/8GB system. Choose SD, 5–8 FPS and a short duration for the first tests.
- A process restart interrupts an active in-process render. Keep the API process running until a job completes.
- Shared cPanel plans can have CPU quotas, memory limits, process recycling and storage limits. Long renders are not guaranteed on shared hosting; test a short SD clip first.
- Vercel should host the Next.js frontend and same-origin API proxy. Do not run long CPU video rendering inside Vercel Functions. Run FastAPI on a persistent host with writable storage and use a public HTTPS backend URL.
- The Vercel proxy accepts small uploads (3.8 MB UI cap). For larger audio/images/video sources, add authenticated direct-to-backend/object-storage uploads rather than increasing serverless request size.

## Test commands

From the project root in PowerShell (backend must be running and `.env` token configured if authentication is enabled):

```powershell
.\scripts\test-cpu-render.ps1
.\scripts\test-reference-image.ps1 -ImagePath "D:\path\to\your-reference.png"
```

Both scripts poll queued CPU jobs until they finish, then download the generated PNG/MP4 outputs into project test folders.

## Creator-studio quick starts

The home screen includes editable prompt starters for a funny vertical Short (30 seconds), a teaching explainer (60 seconds), and a YouTube story (5 minutes). Selecting one sets the YouTube platform, aspect ratio, and duration; the user can edit the prompt before submitting. Video duration and download controls are still the same generation workflow described above.

These are prompt templates, not a new generative model or a timeline editor. Free local CPU rendering remains procedural and cannot guarantee arbitrary scenes or ChatGPT/Gemini-level media quality. For model-based generation, configure compatible self-hosted ComfyUI workflows and models; availability and performance depend on the user's own hardware.
