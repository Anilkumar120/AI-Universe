# Self-hosted ComfyUI workflows

This project connects to your own ComfyUI server and submits API-format workflow graphs to `POST /prompt`. It checks job progress through `GET /history/{prompt_id}` and proxies result files from `GET /view`.

1. Run ComfyUI on your private GPU server.
2. Build an image workflow with the model/nodes you installed. Export **API format** JSON, not the regular UI workflow JSON.
3. Save it as `workflows/image-api.json` on the API server.
4. Put placeholders in the matching node inputs: `{{PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`, `{{WIDTH}}`, `{{HEIGHT}}`.
5. For reference image workflows, set the Load Image node's `image` input to `{{IMAGE_NAME}}`.
6. Repeat for video and cartoon workflows as `video-api.json` and `cartoon-api.json`.
7. Configure `COMFYUI_BASE_URL` and workflow path variables in the API server's `.env`, then restart FastAPI.

The exact workflow graph and required model weights are specific to your ComfyUI nodes and selected model. This repository deliberately does not include fake/default workflows that cannot render on an unconfigured machine.
