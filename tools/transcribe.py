"""Transcripción con Whisper: motor API (whisper-1) o motor local (faster-whisper).

Los trozos de audio se transcriben por separado y se fusionan en un único
transcript con marcas de tiempo globales.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import requests


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    language: str
    segments: list[Segment] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments if s.text.strip()).strip()


def transcribe_chunk_api(
    chunk: Path,
    base_url: str,
    api_key: str,
    model: str = "whisper-1",
    language: str | None = None,
) -> Transcript:
    """Un trozo de audio contra el endpoint compatible con OpenAI /audio/transcriptions."""
    url = base_url.rstrip("/") + "/audio/transcriptions"
    data: dict = {"model": model, "response_format": "verbose_json"}
    if language:
        data["language"] = language
    with open(chunk, "rb") as f:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            data=data,
            files={"file": (chunk.name, f, "audio/mpeg")},
            timeout=1800,
        )
    resp.raise_for_status()
    d = resp.json()
    segs = [
        Segment(float(s.get("start", 0.0)), float(s.get("end", 0.0)), s.get("text", ""))
        for s in d.get("segments", [])
    ]
    if not segs:
        segs = [Segment(0.0, 0.0, d.get("text", ""))]
    return Transcript(language=d.get("language", language or "unknown"), segments=segs)


class LocalWhisper:
    """Carga perezosa de faster-whisper para no exigirlo si solo se usa la API."""

    def __init__(self, model_name: str = "small", device: str = "auto"):
        from faster_whisper import WhisperModel  # type: ignore

        self.model = WhisperModel(model_name, device=device, compute_type="auto")

    def transcribe_chunk(
        self, chunk: Path, language: str | None = None
    ) -> Transcript:
        segments, info = self.model.transcribe(str(chunk), language=language)
        segs = [Segment(s.start, s.end, s.text) for s in segments]
        return Transcript(language=info.language, segments=segs)


def transcribe_all(
    chunks: list[Path],
    *,
    engine: str = "api",
    segment_seconds: int = 900,
    base_url: str = "",
    api_key: str = "",
    stt_model: str = "whisper-1",
    language: str | None = None,
) -> Transcript:
    """Transcribe todos los trozos y devuelve un transcript único con tiempos globales."""
    local: LocalWhisper | None = None
    if engine == "local":
        local = LocalWhisper(model_name=stt_model if stt_model != "whisper-1" else "small")

    merged = Transcript(language=language or "unknown")
    for i, chunk in enumerate(chunks):
        offset = i * segment_seconds
        if engine == "api":
            part = transcribe_chunk_api(
                chunk, base_url, api_key, model=stt_model, language=language
            )
        else:
            part = local.transcribe_chunk(chunk, language=language)  # type: ignore[union-attr]
        if merged.language == "unknown" and part.language:
            merged.language = part.language
        for s in part.segments:
            merged.segments.append(
                Segment(s.start + offset, s.end + offset, s.text.strip())
            )
    return merged
