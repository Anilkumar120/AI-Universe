import httpx
from .config import settings

SYSTEM_PROMPT = (
    "You are a helpful multilingual AI assistant for a private creative studio. "
    "Reply in the same language and style as the user; understand Hindi and Hinglish naturally. "
    "Never claim that you can only assist in Hinglish or any single language. "
    "Help with writing, coding, research, image prompts, video concepts and 3D cartoon production. "
    "When a user gives enough creative direction, use sensible defaults instead of asking a broad list of questions. "
    "Do not claim an image or video has been rendered. Actual rendering is performed only by a configured self-hosted generation workflow. "
    "Be clear, practical and concise. No hosted AI API is permitted."
)


def _model_ids(payload: dict) -> list[str]:
    """Read model identifiers from OpenAI-compatible and llama.cpp model-list shapes."""
    items = payload.get("data") or payload.get("models") or []
    found: list[str] = []
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            # OpenAI-compatible servers normally expose `id`. Some llama.cpp builds
            # expose `model` / `name` instead.
            for key in ("id", "alias", "model", "name"):
                value = item.get(key)
                if isinstance(value, str) and value.strip() and value not in found:
                    found.append(value.strip())
    return found


def _model_urls(base: str) -> tuple[str, str]:
    """Return chat-completions and model-list URLs for supported base URL formats."""
    base = base.rstrip("/")
    if base.endswith("/chat/completions"):
        return base, base.rsplit("/chat/completions", 1)[0] + "/models"
    if base.endswith("/v1"):
        return f"{base}/chat/completions", f"{base}/models"
    return f"{base}/v1/chat/completions", f"{base}/v1/models"


async def chat(message: str, mode: str = "chat", history: list[dict] | None = None) -> dict:
    base = settings.local_llm_base_url.rstrip("/")
    configured_model = settings.local_llm_model.strip()
    if not base or not configured_model:
        return {
            "reply": (
                "The AI backend is connected, but no language model is configured on its "
                "FastAPI server. Set LOCAL_LLM_BASE_URL and LOCAL_LLM_MODEL in the API "
                "deployment environment, then redeploy. A .env file on your PC does not "
                "configure a remote server; the model URL must be reachable from that server. "
                "If the model endpoint is protected, configure LOCAL_LLM_API_KEY there too. "
                "No hosted AI API is called."
            ),
            "model": None,
        }

    chat_url, models_url = _model_urls(base)

    headers = {}
    api_key = (settings.local_llm_api_key or "").strip()
    if api_key and api_key.lower() not in {"not-needed", "none", "null"}:
        headers["Authorization"] = f"Bearer {api_key}"

    async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0), trust_env=False) as client:
        available_models: list[str] = []
        try:
            models_response = await client.get(models_url, headers=headers)
            if models_response.is_success:
                available_models = _model_ids(models_response.json())
        except (httpx.RequestError, ValueError):
            # Some compatible servers don't expose /models. The configured model
            # will still be tried and any chat endpoint error is reported below.
            available_models = []

        candidates = [configured_model]
        for model_id in available_models:
            if model_id not in candidates:
                candidates.append(model_id)

        user_content = message
        if "qwen3" in configured_model.lower() and "/no_think" not in user_content:
            user_content = f"{user_content}\n/no_think"

        system_prompt = SYSTEM_PROMPT
        if mode == "code":
            system_prompt += (
                " You are also an expert software engineering and coding assistant. "
                "Write complete, runnable code when requested; use fenced code blocks with the language name. "
                "Explain where files belong and provide commands in PowerShell when the user uses Windows. "
                "When debugging, identify the cause before proposing a minimal safe fix. "
                "Never claim code was executed or tested unless it actually was."
            )
        # Keep context bounded for small local models (the current starter uses a 1K context).
        history_messages = []
        history_budget = 2400
        for turn in reversed((history or [])[-8:]):
            if not (isinstance(turn, dict) and turn.get("role") in {"user", "assistant"} and isinstance(turn.get("content"), str)):
                continue
            content = turn["content"][:900]
            if len(content) > history_budget:
                content = content[-history_budget:]
            if not content:
                continue
            history_messages.insert(0, {"role": turn["role"], "content": content})
            history_budget -= len(content)
            if history_budget <= 0:
                break
        payload_base = {
            "messages": [
                {"role": "system", "content": system_prompt},
                *history_messages,
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.35 if mode == "code" else 0.5,
            "max_tokens": 768 if mode == "code" else 512,
            "stream": False,
        }

        last_error: httpx.HTTPStatusError | None = None
        for model_id in candidates[:5]:
            payload = {**payload_base, "model": model_id}
            response = await client.post(chat_url, json=payload, headers=headers)
            if response.is_success:
                data = response.json()
                choices = data.get("choices") or []
                if not choices:
                    raise RuntimeError(
                        f"Local model returned HTTP {response.status_code} but no choices: "
                        f"{response.text[:500]}"
                    )
                choice = choices[0]
                content = (choice.get("message") or {}).get("content")
                # Some servers return content as structured text parts.
                if isinstance(content, list):
                    content = "\n".join(
                        str(part.get("text", "")) for part in content if isinstance(part, dict)
                    )
                if not content:
                    content = (choice.get("message") or {}).get("reasoning_content")
                if isinstance(content, str):
                    import re
                    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                if not isinstance(content, str) or not content.strip():
                    raise RuntimeError(
                        "Local model returned an empty message. Check the llama-server console."
                    )
                return {"reply": content.strip(), "model": model_id}
            last_error = httpx.HTTPStatusError(
                f"Upstream returned HTTP {response.status_code}",
                request=response.request,
                response=response,
            )
            # If the server rejects the configured alias/model, try IDs reported by /models.
            if response.status_code not in (400, 404, 422):
                break

        if last_error is not None:
            detail = last_error.response.text[:1200]
            raise RuntimeError(
                f"Local model endpoint returned HTTP {last_error.response.status_code} "
                f"at {chat_url}. Response: {detail}"
            ) from last_error

        raise RuntimeError(f"Could not get a response from local model endpoint: {chat_url}")
