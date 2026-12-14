from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .registry import normalize_ext_name
from .utils import unique_path

VIDEO_FORMATS = {"mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "3gp", "gif"}
AUDIO_FORMATS = {"mp3", "wav", "flac", "aac", "ogg", "m4a", "opus"}
VALID_BITRATES = {"96k", "128k", "192k", "256k", "320k"}


def get_ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe:
            return exe
    except Exception:
        pass
    raise RuntimeError("FFmpeg yürütülebilir dosyası bulunamadı.")


def convert_media_file(
    src_path: Path,
    out_dir: Path,
    target_format: str,
    bitrate: str = "192k",
) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in VIDEO_FORMATS and fmt not in AUDIO_FORMATS:
        raise ValueError(f"Desteklenmeyen medya hedef formatı: {target_format}")

    br = bitrate.strip().lower()
    if br not in VALID_BITRATES:
        br = "192k"

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = unique_path(out_dir, f"{src_path.stem}.{fmt}")

    if normalize_ext_name(src_path.suffix) == fmt:
        shutil.copy2(src_path, out_file)
        return out_file

    ffmpeg = get_ffmpeg_exe()
    args: list[str] = []

    if fmt in {"mp4", "mov", "mkv"}:
        args = [
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", br,
        ]
    elif fmt == "webm":
        args = ["-c:v", "libvpx", "-b:v", "1M", "-c:a", "libopus", "-ar", "48000", "-b:a", br]
    elif fmt == "avi":
        args = ["-c:v", "mpeg4", "-q:v", "5", "-c:a", "libmp3lame", "-b:a", br]
    elif fmt == "flv":
        args = ["-c:v", "flv", "-c:a", "libmp3lame", "-ar", "44100", "-b:a", br]
    elif fmt == "wmv":
        args = ["-c:v", "wmv2", "-c:a", "wmav2", "-b:a", br]
    elif fmt == "3gp":
        args = [
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "mpeg4", "-c:a", "aac", "-ar", "44100", "-b:a", "128k",
        ]
    elif fmt == "gif":
        args = [
            "-vf",
            "fps=12,scale='min(640,iw)':-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
        ]
    elif fmt == "mp3":
        args = ["-vn", "-c:a", "libmp3lame", "-b:a", br]
    elif fmt == "wav":
        args = ["-vn", "-c:a", "pcm_s16le"]
    elif fmt == "flac":
        args = ["-vn", "-c:a", "flac"]
    elif fmt in {"aac", "m4a"}:
        args = ["-vn", "-c:a", "aac", "-b:a", br]
    elif fmt == "ogg":
        args = ["-vn", "-c:a", "libvorbis", "-b:a", br]
    elif fmt == "opus":
        args = ["-vn", "-c:a", "libopus", "-ar", "48000", "-b:a", br]

    inputs = []
    if normalize_ext_name(src_path.suffix) in AUDIO_FORMATS and fmt in VIDEO_FORMATS:
        inputs = ["-f", "lavfi", "-i", "color=c=0x1a1c20:s=640x360:r=15",
                  "-map", "1:v:0", "-map", "0:a:0", "-shortest"]
        if fmt == "gif":
            inputs = []
            args = ["-filter_complex", "showwaves=s=480x160:mode=line:rate=12:colors=0x8b9aff", "-an"]
    cmd = [
        ffmpeg,
        "-nostdin",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_path),
        *inputs,
        *args,
        str(out_file),
    ]
    res = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace",
                         creationflags=subprocess.CREATE_NO_WINDOW)
    if res.returncode != 0 or not out_file.exists():
        err_detail = (res.stderr or res.stdout or "Bilinmeyen FFmpeg hatası").strip()
        raise ValueError(f"FFmpeg dönüştürme hatası ({src_path.name} -> {fmt}): {err_detail}")
    return out_file
