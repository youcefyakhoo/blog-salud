"""Descarga de video (yt-dlp) y manipulación de audio (ffmpeg).

Flujo: video → audio.wav (16 kHz mono) → audio.mp3 comprimido → trozos
exactos de N minutos listos para Whisper.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def _run(cmd: list[str]) -> str:
    proc = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if proc.returncode != 0:
        raise MediaError(f"Falló el comando: {' '.join(cmd)}\n{proc.stdout[-2000:]}")
    return proc.stdout


def ensure_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaError(
                f"No se encontró '{tool}'. Instala ffmpeg "
                "(Debian/Ubuntu: sudo apt install ffmpeg · macOS: brew install ffmpeg)."
            )


def download_video(url: str, out_dir: Path) -> Path:
    """Descarga un video con yt-dlp (YouTube, Facebook, Vimeo, X, etc.)."""
    try:
        import yt_dlp
    except ImportError as e:
        raise MediaError("Falta yt-dlp: pip install -r tools/requirements.txt") from e

    out_dir.mkdir(parents=True, exist_ok=True)
    ydl_opts = {
        "outtmpl": str(out_dir / "video.%(ext)s"),
        "format": "bestvideo*+bestaudio/best",
        "noplaylist": True,
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": False,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    candidates = sorted(
        out_dir.glob("video.*"), key=lambda p: p.stat().st_size, reverse=True
    )
    if not candidates:
        raise MediaError("yt-dlp no produjo ningún archivo de video.")
    return candidates[0]


def extract_audio(video: Path, out_dir: Path) -> Path:
    """Extrae el audio a WAV 16 kHz mono (formato ideal para Whisper)."""
    ensure_ffmpeg()
    out = out_dir / "audio.wav"
    _run(
        [
            "ffmpeg", "-y", "-i", str(video), "-vn",
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out),
        ]
    )
    return out


def compress_for_upload(wav: Path, out_dir: Path) -> Path:
    """Comprime a MP3 64 kbps mono para la API de transcripción (límite 25 MB)."""
    ensure_ffmpeg()
    out = out_dir / "audio.mp3"
    _run(
        [
            "ffmpeg", "-y", "-i", str(wav),
            "-codec:a", "libmp3lame", "-b:a", "64k", "-ac", "1", str(out),
        ]
    )
    return out


def duration_seconds(media: Path) -> float:
    ensure_ffmpeg()
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(media),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError as e:
        raise MediaError(f"No se pudo leer la duración de {media}") from e


def split_audio(mp3: Path, out_dir: Path, segment_seconds: int = 900) -> list[Path]:
    """Divide el audio en trozos de duración exacta (por defecto 15 min).

    Cortes exactos con -ss/-t por archivo: así las marcas de tiempo de cada
    trozo se recalculan sin deriva sumando i * segment_seconds.
    """
    ensure_ffmpeg()
    total = duration_seconds(mp3)
    n = max(1, math.ceil(total / segment_seconds))
    chunks: list[Path] = []
    for i in range(n):
        start = i * segment_seconds
        part = out_dir / f"segmento_{i:03d}.mp3"
        _run(
            [
                "ffmpeg", "-y",
                "-ss", str(start), "-t", str(segment_seconds),
                "-i", str(mp3),
                "-codec:a", "libmp3lame", "-b:a", "64k", "-ac", "1",
                str(part),
            ]
        )
        chunks.append(part)
    return chunks
