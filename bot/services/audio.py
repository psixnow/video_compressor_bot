from pathlib import Path

from bot.config import settings
from bot.services.common import FFmpegError, run_ffmpeg


async def extract_audio(src: Path, dst: Path) -> None:
    """Извлекает звук из видео в MP3 (VBR ~190 kbps)."""
    code, _, err = await run_ffmpeg(
        [
            settings.ffmpeg_bin, "-y",
            "-i", str(src),
            "-vn",                     # без видеодорожки
            "-acodec", "libmp3lame",
            "-q:a", "2",               # VBR, качество ~190 kbps
            str(dst),
        ]
    )
    if code != 0:
        raise FFmpegError(f"ffmpeg audio extract failed: {err}")
    if not dst.exists() or dst.stat().st_size < 1024:
        raise FFmpegError("В видео нет аудиодорожки или файл получился пустым")