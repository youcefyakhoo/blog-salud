# Blog Salud 🩺

Blog de salud en español con un pipeline automático: **video → audio → Whisper → artículo revisado → publicación**.

El flujo completo:

1. **Subes un video** (o pegas una URL de YouTube, Facebook, Vimeo, X…).
2. **Se extrae el audio** con `ffmpeg` y **se divide en trozos** de 15 minutos (para respetar el límite de 25 MB de Whisper).
3. **Whisper transcribe** el audio (con marcas de tiempo) y el texto **se traduce/redacta al español**.
4. **Se redacta el artículo**: título, resumen, subtítulos, imagen propia y fuentes reales.
5. **Revisión médica**: se verifican avisos, fuentes y lenguaje (sin afirmaciones absolutas ni diagnósticos).
6. **Se guarda en el repositorio** (`content/posts/` + `content/images/`) y, al hacer push, **Cloudflare Pages despliega el sitio automáticamente**.

---

## Estructura

```
├── build.js                  # Generador estático (Markdown → HTML)
├── content/
│   ├── posts/                # Artículos en Markdown con front-matter
│   └── images/               # Portadas de los artículos
├── assets/                   # CSS e imágenes del sitio
├── tools/                    # Pipeline de procesamiento
│   ├── pipeline.py           # Orquestador: video → artículo
│   ├── media.py              # yt-dlp (descarga) + ffmpeg (audio y troceado)
│   ├── transcribe.py         # Whisper (API o local vía faster-whisper)
│   ├── writing.py            # Traducción y redacción del artículo (LLM)
│   ├── medical_review.py     # Revisión de afirmaciones médicas
│   ├── server.py             # Servicio web para Render/local
│   └── requirements.txt      # Dependencias Python
├── render.yaml               # Despliegue del procesador en Render
└── dist/                     # Sitio generado (lo publica Cloudflare Pages)
```

## Requisitos

- **Node.js ≥ 18** (para generar el sitio)
- **Python ≥ 3.9** (para el pipeline)
- **ffmpeg** en el PATH (`sudo apt install ffmpeg` / `brew install ffmpeg`)

## Puesta en marcha

```bash
npm ci                              # dependencias del sitio
npm run build                       # genera dist/
npm run serve                       # vista previa en http://localhost:8080
```

## El pipeline paso a paso

```bash
pip install -r tools/requirements.txt

# Opción A: transcripción con la API de OpenAI (recomendada)
export LLM_API_KEY="sk-..."
python tools/pipeline.py --url "https://www.youtube.com/watch?v=ID" --image mi-portada.jpg

# Opción B: transcripción local con faster-whisper (sin API, gratis)
pip install -r tools/requirements-local.txt
python tools/pipeline.py --file charla.mp4 --engine local --stt-model small
```

También puedes usar un archivo local (`--file video.mp4`), una pista de título (`--title "..."`) y controlar el troceado (`--segment-minutes 15`). Si no pasas `--image`, se genera una portada SVG propia con el título (sin problemas de licencia).

El artículo terminado se guarda en `content/posts/YYYY-MM-DD-slug.md` y la portada en `content/images/`. Después solo queda:

```bash
npm run build
git add content/ && git commit -m "Nuevo artículo" && git push
```

### Configuración de la API (opcional)

| Variable | Descripción |
| --- | --- |
| `LLM_API_KEY` (o `OPENAI_API_KEY`) | Clave de la API |
| `LLM_BASE_URL` (o `OPENAI_BASE_URL`) | URL base (por defecto `https://api.openai.com/v1`) |
| `LLM_MODEL` | Modelo de chat (por defecto `gpt-4o-mini`) |

Cualquier proveedor compatible con OpenAI (Azure, Groq, local…) funciona indicando su `LLM_BASE_URL`.

## Revisión médica

`tools/medical_review.py` comprueba cada artículo antes de publicarlo:

- ✅ Aviso de que **no sustituye** al profesional de la salud (y que no es un diagnóstico).
- ✅ Sección **"Cuándo consultar a un profesional"** con señales de alarma.
- ✅ Sección **"Fuentes"** con al menos 3 enlaces reales (OMS, Mayo Clinic, NHS…).
- ✅ Lenguaje de evidencia: rechaza términos como *cura*, *garantiza*, *milagro*, *100%*…

```bash
python tools/medical_review.py content/posts/*.md
```

La revisión se ejecuta sola dentro del pipeline; si encuentra errores, guarda el borrador y no publica (salvo `--allow-review-fail`).

## Publicación

### Cloudflare Pages (recomendado, despliegue automático)

1. Sube este repositorio a GitHub.
2. En el panel de Cloudflare: **Workers & Pages → Create → Pages → Connect to Git** y elige el repositorio.
3. Configura el build:
   - **Build command:** `npm run build`
   - **Build output directory:** `dist`
   - **Node version:** variable de entorno `NODE_VERSION = 20`
4. Cada `push` despliega el sitio automáticamente en `https://tu-proyecto.pages.dev`.

Alternativa desde tu máquina: `npx wrangler pages deploy dist`.

### Render (servicio de procesamiento web)

`render.yaml` deja listo un servicio web con `ffmpeg` incluido: sube el repo en **Render → New → Blueprint**, configura la variable `LLM_API_KEY` y obtendrás una web para subir videos o pegar URLs y descargar los artículos generados.

### Vercel / Netlify

El sitio es estático (solo `dist/`), así que también puede desplegarse en Vercel o Netlify con build `npm run build` y output `dist`.

## Notas importantes

- **Derechos de autor:** procesa solo material propio, con licencia o con permiso. `yt-dlp` es una herramienta técnica; el uso legítimo es responsabilidad de quien la usa.
- **Límite de Whisper:** la API acepta archivos de hasta 25 MB; por eso el pipeline comprime el audio a MP3 64 kbps y lo divide automáticamente en trozos.
- **Salud:** el contenido del blog es informativo y educativo; no sustituye la atención profesional. El pipeline está diseñado para reforzar ese aviso en cada artículo.

## ¿Y después de la transcripción?

El pipeline continúa solo: traduce/redacta en español, escribe el artículo con su estructura, añade la portada, pasa la revisión médica y deja todo listo en `content/`. Solo tienes que hacer `git push` y Cloudflare Pages publica la nueva versión.
