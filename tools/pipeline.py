"""Pipeline Blog Salud: video → audio → Whisper → español → artículo revisado.

Ejemplos:
    python tools/pipeline.py --url "https://www.youtube.com/watch?v=..."
    python tools/pipeline.py --file charla.mp4 --image portada.jpg
    python tools/pipeline.py --url ... --engine local --stt-model small

Pasos:
  1. Descarga del video (yt-dlp) o uso de un archivo local.
  2. Extracción del audio (ffmpeg) y división en trozos de N minutos.
  3. Transcripción con Whisper (API o local), con marcas de tiempo.
  4. Traducción/redacción en español (si el audio no está en español).
  5. Redacción del artículo (título, resumen, subtítulos, fuentes, avisos).
  6. Revisión médica del lenguaje y las afirmaciones.
  7. Guardado del artículo en content/posts/ y la imagen en content/images/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
import unicodedata
from pathlib import Path

try:  # funciona como 'python tools/pipeline.py' y como 'python -m tools.pipeline'
    from tools import media, transcribe, writing
    from tools.medical_review import review
except ImportError:
    import media
    import transcribe
    import writing
    from medical_review import review

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POSTS = ROOT / "content" / "posts"
DEFAULT_IMAGES = ROOT / "content" / "images"


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "articulo"


def log(msg: str) -> None:
    print(msg, flush=True)


def make_placeholder_cover(title: str, dest: Path) -> Path:
    """Portada SVG propia (sin licencias de por medio) con el título del artículo."""
    words = title.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > 26 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    lines = lines[:4]
    texts = "\n".join(
        f'  <text x="80" y="{200 + i * 58}" font-family="Georgia, serif" font-size="42" fill="#ffffff">{w}</text>'
        for i, w in enumerate(lines)
    )
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0e7c66"/>
      <stop offset="100%" stop-color="#0a5c4c"/>
    </linearGradient>
  </defs>
  <rect width="1280" height="720" fill="url(#g)"/>
  <circle cx="1120" cy="120" r="180" fill="#ffffff" opacity="0.08"/>
  <circle cx="160" cy="620" r="220" fill="#ffffff" opacity="0.06"/>
{texts}
  <text x="80" y="640" font-family="system-ui, sans-serif" font-size="26" fill="#d7efe8">Blog Salud · basado en evidencia</text>
</svg>
'''
    dest.write_text(svg, encoding="utf-8")
    return dest


def parse_front_title(md: str) -> str:
    m = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', md, re.M)
    return m.group(1).strip() if m else ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Pipeline video → artículo de salud")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="URL del video (YouTube, Facebook, Vimeo, X...)")
    src.add_argument("--file", type=Path, help="Archivo de video/audio local")
    ap.add_argument("--image", type=Path, help="Imagen de portada propia (si no, se genera una)")
    ap.add_argument("--title", help="Pista de título para el redactor")
    ap.add_argument("--out", type=Path, default=DEFAULT_POSTS, help="Carpeta de artículos")
    ap.add_argument("--work", type=Path, default=None, help="Carpeta de trabajo")
    ap.add_argument("--engine", choices=("api", "local"), default="api",
                    help="Motor de Whisper: api (por defecto) o local (faster-whisper)")
    ap.add_argument("--stt-model", default=None, help="whisper-1 (API) o small/medium (local)")
    ap.add_argument("--llm-model", default=None, help="Modelo de chat para redacción")
    ap.add_argument("--segment-minutes", type=float, default=15,
                    help="Minutos por trozo de audio (por defecto 15)")
    ap.add_argument("--language", default=None, help="Idioma del audio (ISO); autodetección si se omite")
    ap.add_argument("--allow-review-fail", action="store_true",
                    help="Publica aunque la revisión médica falle")
    ap.add_argument("--keep-work", action="store_true", help="Conserva los archivos intermedios")
    args = ap.parse_args()

    base_url, api_key, llm_model = writing.api_config()
    llm_model = args.llm_model or llm_model
    stt_model = args.stt_model or ("whisper-1" if args.engine == "api" else "small")
    if args.engine == "api" and not api_key:
        log("✗ Configura LLM_API_KEY (o OPENAI_API_KEY) para usar el motor API, "
            "o usa --engine local con faster-whisper instalado.")
        return 2

    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    work = args.work or (ROOT / ".pipeline-work" / ts)
    work.mkdir(parents=True, exist_ok=True)
    seg_seconds = int(args.segment_minutes * 60)

    log(f"[1/7] Origen: {args.url or args.file}")
    video = args.file
    if args.url:
        video = media.download_video(args.url, work)

    log("[2/7] Extracción y compresión del audio…")
    wav = media.extract_audio(video, work)
    mp3 = media.compress_for_upload(wav, work)
    chunks = media.split_audio(mp3, work, segment_seconds=seg_seconds)
    log(f"      {len(chunks)} trozo(s) de ≤{args.segment_minutes} min listos para Whisper")

    log(f"[3/7] Transcripción con Whisper (motor: {args.engine}, modelo: {stt_model})…")
    t = transcribe.transcribe_all(
        chunks,
        engine=args.engine,
        segment_seconds=seg_seconds,
        base_url=base_url,
        api_key=api_key,
        stt_model=stt_model,
        language=args.language,
    )
    (work / "transcripcion.txt").write_text(t.text, encoding="utf-8")
    log(f"      Idioma detectado: {t.language} · {len(t.text)} caracteres")

    if t.language.startswith("es"):
        log("[4/7] El audio ya está en español: se usa el transcript tal cual.")
        transcript_es = t.text
    else:
        log("[4/7] Traducción al español…")
        transcript_es = writing.translate_to_spanish(t.text, base_url, api_key, llm_model)
        (work / "transcripcion_es.txt").write_text(transcript_es, encoding="utf-8")

    today = dt.date.today().isoformat()
    log("[5/7] Redacción del artículo…")
    article = writing.write_article(
        transcript_es,
        title_hint=args.title or "",
        image_path="/images/portada.svg",  # se reescribe tras guardar la imagen
        date_iso=today,
        base=base_url,
        key=api_key,
        model=llm_model,
        source_lang=t.language,
    )

    title = parse_front_title(article) or args.title or "Artículo"
    slug = slugify(title)

    # Imagen de portada
    DEFAULT_IMAGES.mkdir(parents=True, exist_ok=True)
    if args.image:
        ext = args.image.suffix.lower() or ".jpg"
        img_dest = DEFAULT_IMAGES / f"{slug}{ext}"
        shutil.copyfile(args.image, img_dest)
    else:
        img_dest = DEFAULT_IMAGES / f"{slug}.svg"
        make_placeholder_cover(title, img_dest)
    img_url = f"/images/{img_dest.name}"
    article = re.sub(r"^image:\s*.*$", f"image: {img_url}", article, count=1, flags=re.M)
    log(f"      Imagen: {img_dest.relative_to(ROOT)}")

    log("[6/7] Revisión médica del artículo…")
    report = review(article)
    for c in report["checks"]:
        log(f"      ✓ {c}")
    for w in report["warnings"]:
        log(f"      ⚠ {w}")
    for e in report["errors"]:
        log(f"      ✗ {e}")
    if not report["ok"] and not args.allow_review_fail:
        (work / "articulo_borrador.md").write_text(article, encoding="utf-8")
        log("✗ La revisión médica encontró errores. Borrador guardado en "
            f"{work / 'articulo_borrador.md'} (usa --allow-review-fail para publicar igualmente).")
        return 1

    log("[7/7] Guardado en el repositorio…")
    args.out.mkdir(parents=True, exist_ok=True)
    dest = args.out / f"{today}-{slug}.md"
    dest.write_text(article, encoding="utf-8")
    log(f"      ARTICULO: {dest.relative_to(ROOT)}")

    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)

    log("\n✔ Listo. Siguientes pasos:")
    log("   npm run build            # regenera dist/")
    log("   git add content/ && git commit -m 'Nuevo artículo' && git push")
    log("   (Cloudflare Pages despliega el sitio automáticamente al hacer push)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
