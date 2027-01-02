from urllib.parse import parse_qsl, urlencode
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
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
    local_api_url: str = "http://127.0.0.1:8081"

    # Список ID админов через запятую, например: "123456789,987654321"
    admin_ids: str = "7127764763"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        if v.startswith("postgres://"):
            v = "postgresql+asyncpg://" + v[len("postgres://"):]
        elif v.startswith("postgresql://"):
            v = "postgresql+asyncpg://" + v[len("postgresql://"):]
        if "?" in v:
            base, query = v.split("?", 1)
            params = [
                (k, val)
                for k, val in parse_qsl(query, keep_blank_values=True)
                if k != "sslmode"
            ]
            v = base + ("?" + urlencode(params) if params else "")
        return v

    @field_validator("local_api_url", mode="before")
    @classmethod
    def normalize_local_api_url(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        v = v.strip().rstrip("/")
        if not v.startswith(("http://", "https://")):
            v = "http://" + v
        return v

    @property
    def admin_id_set(self) -> set[int]:
        result: set[int] = set()
        for part in self.admin_ids.split(","):
            part = part.strip()
            if part.isdigit():
                result.add(int(part))
        return result

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_id_set


settings = Settings()
