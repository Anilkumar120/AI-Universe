from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = (
    API_ROOT.parents[1]
    if API_ROOT.name == "api" and API_ROOT.parent.name == "services"
    else API_ROOT
)
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    app_env: str = "development"
    api_auth_token: str = ""
    auth_shared_secret: str = ""
    daily_chat_limit: int = 5
    local_llm_base_url: str = ""
    local_llm_model: str = ""
    local_llm_api_key: str = "not-needed"
    database_url: str = ""
    upload_dir: str = "data/uploads"
    data_dir: str = "data"
    max_upload_mb: int = 50
    cors_origins: str = "http://localhost:3000"
    redis_url: str = "redis://localhost:6379/0"
    comfyui_base_url: str = ""
    comfyui_image_workflow: str = ""
    comfyui_video_workflow: str = ""
    comfyui_cartoon_workflow: str = ""
    comfyui_timeout_seconds: int = 60
    cpu_generation_enabled: bool = False
    openai_api_key: str = ""
    openai_image_model: str = "gpt-image-2.6-sunburst"
    gemini_api_key: str = ""
    gemini_video_model: str = "gemini-omni-1.2-flash"
    hosted_generation_timeout_seconds: int = 900

    model_config = SettingsConfigDict(env_file=str(ENV_FILE), extra="ignore")

    @property
    def absolute_upload_dir(self) -> Path:
        path = Path(self.upload_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def absolute_data_dir(self) -> Path:
        path = Path(self.data_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def absolute_generated_dir(self) -> Path:
        return self.absolute_data_dir / "generated"


settings = Settings()
