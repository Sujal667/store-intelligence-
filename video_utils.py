import hashlib
import os
import subprocess
from typing import Optional

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WEB_CACHE_DIR = os.path.join(BASE_DIR, "videos", "web_cache")


def _get_ffmpeg_exe() -> Optional[str]:
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def ensure_web_playable_mp4(source_path: str) -> str:
    """
    Returns a browser-playable H.264 (+faststart, yuv420p, <=720p) MP4 path
    for smooth streaming in Chrome/Edge/Safari/Streamlit and over tunnels.
    Falls back to source_path if ffmpeg is unavailable or conversion fails.
    """
    if not source_path or not os.path.exists(source_path):
        return source_path

    os.makedirs(WEB_CACHE_DIR, exist_ok=True)
    stat = os.stat(source_path)
    key = f"{os.path.abspath(source_path)}:{stat.st_size}:{int(stat.st_mtime)}"
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()[:10]
    stem = os.path.splitext(os.path.basename(source_path))[0].replace(" ", "_")
    cached_path = os.path.join(WEB_CACHE_DIR, f"{stem}_{digest}.mp4")

    if os.path.exists(cached_path) and os.path.getsize(cached_path) > 10_000:
        return cached_path

    ffmpeg_exe = _get_ffmpeg_exe()
    if not ffmpeg_exe:
        return source_path

    tmp_path = cached_path + ".tmp.mp4"
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        source_path,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "scale='min(1280,iw)':-2",
        "-movflags",
        "+faststart",
        "-an",
        tmp_path,
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
        )
        if result.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10_000:
            os.replace(tmp_path, cached_path)
            return cached_path
    except Exception:
        pass
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    return source_path
