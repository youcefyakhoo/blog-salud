"""Revisión editorial y de afirmaciones médicas de un artículo en Markdown.

Comprueba estructura, avisos, fuentes y lenguaje (sin afirmaciones absolutas
ni presentar el contenido como diagnóstico). Uso:

    python tools/medical_review.py ruta/al/articulo.md [mas.md ...]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Términos que no deben aparecer en un artículo de salud divulgativo.
ERROR_TERMS = [
    "cura", "curar", "milagro", "garantiza", "garantía de curación",
    "100%", "sin efectos secundarios", "elimina el", "desintoxica",
    "remedio infalible", "todos deben", "diagnóstico definitivo",
]
WARN_TERMS = ["siempre ", "nunca ", "nadie debe"]

MIN_LINKS_FUENTES = 3
MIN_CHARS = 1200


def _front_matter(md: str) -> tuple[dict, str]:
    m = re.match(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n?", md)
    if not m:
        return {}, md
    data = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if kv:
            data[kv.group(1)] = kv.group(2).strip().strip("\"'")
    return data, md[m.end():]


def review(markdown: str) -> dict:
    data, body = _front_matter(markdown)
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[str] = []
    low = body.lower()

    # 1. Front-matter
    for field in ("title", "description", "date", "image"):
        if data.get(field):
            checks.append(f"front-matter: '{field}' presente")
        else:
            errors.append(f"front-matter: falta '{field}'")

    # 2. Longitud mínima
    if len(body) >= MIN_CHARS:
        checks.append("longitud suficiente del cuerpo")
    else:
        warnings.append(f"cuerpo corto ({len(body)} caracteres; mínimo recomendado {MIN_CHARS})")

    # 3. Estructura con subtítulos
    if re.search(r"^##\s+\S", body, re.M):
        checks.append("estructura con subtítulos (##)")
    else:
        errors.append("faltan subtítulos (##) en el cuerpo")

    # 4. Aviso médico: que no se presente como diagnóstico ni sustituya al profesional
    if "no sustituye" in low:
        checks.append("aviso: 'no sustituye' presente")
    else:
        errors.append("falta el aviso 'No sustituye el criterio de un profesional...'")
    if re.search(r"aviso m[ée]dico", low):
        checks.append("sección de aviso médico presente")
    else:
        warnings.append("no se encontró una sección explícita 'Aviso médico'")

    # 5. Cuándo consultar a un profesional
    if re.search(r"cu[áa]ndo[^#]{0,200}(profesional|m[ée]dic)", low):
        checks.append("sección 'Cuándo consultar a un profesional' presente")
    else:
        errors.append("falta la sección 'Cuándo consultar a un profesional'")

    # 6. Fuentes con URLs reales
    fm = re.search(r"^##\s+.*fuente.*$", body, re.M | re.I)
    if fm:
        tail = body[fm.end():]
        next_h = re.search(r"^##\s+", tail, re.M)
        fuentes = tail[: next_h.start()] if next_h else tail
        n_links = len(re.findall(r"https?://\S+", fuentes))
        if n_links >= MIN_LINKS_FUENTES:
            checks.append(f"fuentes: {n_links} enlaces")
        else:
            errors.append(f"fuentes: solo {n_links} enlaces (mínimo {MIN_LINKS_FUENTES})")
    else:
        errors.append("falta la sección '## Fuentes'")

    # 7. Lenguaje de afirmaciones absolutas
    for term in ERROR_TERMS:
        for m in re.finditer(re.escape(term.lower()), low):
            line = body[: m.start()].count("\n") + 1
            errors.append(f"término desaconsejado '{term}' (línea ~{line})")
    for term in WARN_TERMS:
        if term.lower() in low:
            warnings.append(f"revisar uso de '{term.strip()}' (afirmación absoluta)")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


def main(argv: list[str]) -> int:
    if not argv:
        print("Uso: python tools/medical_review.py articulo.md [...]")
        return 2
    overall_ok = True
    for arg in argv:
        path = Path(arg)
        if not path.exists():
            print(f"✗ No existe: {path}")
            overall_ok = False
            continue
        report = review(path.read_text(encoding="utf-8"))
        status = "✓" if report["ok"] else "✗"
        print(f"\n{status} {path}")
        for c in report["checks"]:
            print(f"   ✓ {c}")
        for w in report["warnings"]:
            print(f"   ⚠ {w}")
        for e in report["errors"]:
            print(f"   ✗ {e}")
        overall_ok = overall_ok and report["ok"]
    print("\nResultado:", "APROBADO" if overall_ok else "CON OBSERVACIONES")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
