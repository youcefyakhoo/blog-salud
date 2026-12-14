"""Traducción al español y redacción del artículo con un LLM compatible con OpenAI.

Variables de entorno:
  LLM_API_KEY / OPENAI_API_KEY   clave de la API
  LLM_BASE_URL / OPENAI_BASE_URL URL base (por defecto https://api.openai.com/v1)
  LLM_MODEL                      modelo de chat (por defecto gpt-4o-mini)
"""

from __future__ import annotations

import os
import re

import requests

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_LLM_MODEL = "gpt-4o-mini"


def api_config() -> tuple[str, str, str]:
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    base = (
        os.environ.get("LLM_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or DEFAULT_BASE_URL
    )
    model = os.environ.get("LLM_MODEL") or DEFAULT_LLM_MODEL
    return base, key, model


def _chat(base: str, key: str, model: str, system: str, user: str,
          temperature: float = 0.4, max_tokens: int = 4000) -> str:
    resp = requests.post(
        base.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=900,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def _split_chunks(text: str, size: int = 6000) -> list[str]:
    """Trocea por oraciones respetando un máximo aproximado de caracteres."""
    parts = re.split(r"(?<=[.!?…])\s+", text)
    chunks, cur = [], ""
    for p in parts:
        if len(cur) + len(p) + 1 > size and cur:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        chunks.append(cur)
    return chunks or [text[:size]]


def translate_to_spanish(text: str, base: str, key: str, model: str) -> str:
    """Traduce un transcript al español neutro sin añadir ni quitar información."""
    system = (
        "Eres traductor médico-científico. Traduce al español neutro fielmente: "
        "sin resumir, sin añadir ni quitar información. Conserva los términos "
        "médicos precisos y los nombres propios. Devuelve solo la traducción."
    )
    out = []
    for chunk in _split_chunks(text):
        out.append(_chat(base, key, model, system, chunk, temperature=0.2))
    return "\n".join(out)


ARTICLE_SYSTEM = (
    "Eres redactor de contenidos de salud para un blog divulgativo en español. "
    "Escribas claro, riguroso y basado en evidencia. Reglas estrictas: "
    "(1) nunca copies literalmente el material de origen; redacta con tus palabras; "
    "(2) no inventes cifras ni estudios; si algo no está en el material, omítelo; "
    "(3) evita afirmaciones absolutas ('cura', 'garantiza', 'milagro', '100%'); "
    "usa lenguaje de evidencia ('se asocia con', 'puede ayudar'); "
    "(4) el contenido es informativo: nunca presentes el artículo como diagnóstico "
    "ni tratamiento personalizado; "
    "(5) incluye siempre secciones de fuentes reales y aviso médico."
)


def write_article(
    transcript_es: str,
    *,
    title_hint: str,
    image_path: str,
    date_iso: str,
    base: str,
    key: str,
    model: str,
    source_lang: str = "",
) -> str:
    """Genera el artículo completo en Markdown con front-matter."""
    user = f"""Redacta un artículo de blog en español a partir de esta transcripción.

Material de origen (idioma detectado: {source_lang or 'desconocido'}):
---
{transcript_es[:40000]}
---

Formato EXACTO de salida (Markdown, sin cercar el resultado en ```):

---
title: "Título atractivo y preciso (máx. 70 caracteres)"
description: "Resumen SEO de una frase (máx. 160 caracteres)"
date: {date_iso}
author: "Equipo Blog Salud"
tags: [etiqueta1, etiqueta2, etiqueta3, etiqueta4]
image: {image_path}
---

## Resumen
- 3 o 4 puntos clave en lista.

(1 o 2 párrafos de introducción contextualizando el tema.)

## subtítulo descriptivo
(contenido...)

## subtítulo descriptivo
(contenido...)

## Cuándo consultar a un profesional
- Lista con señales de alarma y cuándo buscar atención profesional.

## Fuentes
- 3 a 5 referencias REALES y verificables (OMS, CDC, Mayo Clinic, NHS, NIH, MedlinePlus, sociedades científicas), cada una con su URL completa.

## Aviso médico
Este contenido es informativo y educativo. No sustituye el criterio de un profesional de la salud ni constituye un diagnóstico o un tratamiento personalizado.

Longitud total: entre 900 y 1400 palabras. Usa subtítulos ## claros, listas cuando ayuden y negritas para conceptos clave."""
    if title_hint:
        user += f"\n\nPista de título (puedes mejorarla): {title_hint}"

    raw = _chat(base, key, model, ARTICLE_SYSTEM, user, temperature=0.5, max_tokens=6000)
    # El modelo a veces envuelve el resultado en un bloque de código: lo limpiamos.
    m = re.search(r"```(?:markdown)?\s*([\s\S]*?)```", raw)
    if m and m.group(1).strip().startswith("---"):
        raw = m.group(1).strip()
    return raw
