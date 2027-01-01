import asyncio
import json
from pathlib import Path

from bot.config import settings
from bot.services.common import FFmpegError, run_ffmpeg as _run


class FFmpegError(Exception):
    pass


async def _run(cmd: list[str]) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    return proc.returncode, out.decode(errors="ignore"), err.decode(errors="ignore")


async def probe_duration(path: Path) -> float:
    code, out, err = await _run(
        [
            settings.ffprobe_bin,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path),
        ]
    )
    if code != 0:
        raise FFmpegError(f"ffprobe failed: {err}")
    data = json.loads(out or "{}")
    return float(data.get("format", {}).get("duration", 0.0))


async def compress_to_size(
    src: Path,
    dst: Path,
    target_mb: float,
    duration: float,
) -> None:
    """
    Сжимает видео до целевого размера через двухпроходный режим.
    Точный контроль битрейта: video_bitrate = (target_bytes * 8 / duration) - audio_bitrate
    """
    audio_kbps = 96
    target_bytes = target_mb * 1024 * 1024
    if duration <= 0:
        raise FFmpegError("Не удалось определить длительность видео")

    total_kbps = (target_bytes * 8) / duration / 1000
    video_kbps = max(int(total_kbps - audio_kbps), 100)

    passlog = dst.with_suffix(".passlog")

    # Проход 1 — собираем статистику, результат никуда не пишем.
    # "-f null -" работает и на Windows, и на Linux/macOS.
    code, _, err = await _run(
        [
            settings.ffmpeg_bin, "-y",
            "-i", str(src),
            "-c:v", "libx264",
            "-b:v", f"{video_kbps}k",
            "-pass", "1",
            "-passlogfile", str(passlog),
            "-an",
            "-f", "null",
            "-",
        ]
    )
    if code != 0:
        raise FFmpegError(f"ffmpeg pass1 failed: {err}")

    # Проход 2 — пишем итоговый файл.
    code, _, err = await _run(
        [
            settings.ffmpeg_bin, "-y",
            "-i", str(src),
            "-c:v", "libx264",
            "-b:v", f"{video_kbps}k",
            "-pass", "2",
            "-passlogfile", str(passlog),
            "-c:a", "aac",
            "-b:a", f"{audio_kbps}k",
            "-movflags", "+faststart",
            str(dst),
        ]
    )
    if code != 0:
        raise FFmpegError(f"ffmpeg pass2 failed: {err}")

    # Чистим passlog-файлы в той же папке, где они создавались.
    for p in passlog.parent.glob(f"{passlog.name}*"):
        p.unlink(missing_ok=True)