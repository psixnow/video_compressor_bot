from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # игнорировать лишние переменные из .env
    )

    bot_token: str
    max_download_mb: int = 2000
    max_upload_mb: int = 2000
    tmp_dir: str = "./tmp"
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"

    database_url: str = "postgresql+asyncpg://bot:bot@localhost:5432/videobot"
    free_daily_compressions: int = 3
    free_daily_audio: int = 3

    # URL локального Bot API сервера
    local_api_url: str = "http://127.0.0.1:8081"


settings = Settings()