"""Servicio web del pipeline Blog Salud (para Render o local).

Sube un video o pega una URL, y el servicio ejecuta el pipeline completo:
video → audio → Whisper → artículo en español → revisión médica.

    uvicorn tools.server:app --host 0.0.0.0 --port $PORT
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

ROOT = Path(__file__).resolve().parent.parent
WORK_ROOT = ROOT / ".pipeline-work"
JOBS: dict[str, dict] = {}

app = FastAPI(title="Blog Salud · Procesador de video")

PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Blog Salud · Procesador de video</title>
<style>
  body { font-family: system-ui, sans-serif; background: #f6faf8; color: #16232b;
         max-width: 720px; margin: 3rem auto; padding: 0 1.2rem; }
  h1 { color: #0e7c66; }
  form { background: #fff; border: 1px solid #e0eae6; border-radius: 14px;
         padding: 1.5rem; display: grid; gap: 1rem; }
  label { font-weight: 600; display: grid; gap: .35rem; }
  input, button { font: inherit; padding: .65rem .8rem; border-radius: 8px;
                  border: 1px solid #cddcd6; }
  button { background: #0e7c66; color: #fff; border: 0; font-weight: 700; cursor: pointer; }
  button:disabled { opacity: .5; }
  #status { margin-top: 1.4rem; background: #e2f2ed; border-radius: 12px;
            padding: 1rem; white-space: pre-wrap; font-family: ui-monospace, monospace;
            font-size: .85rem; display: none; }
  .hint { color: #52666f; font-size: .92rem; }
</style>
</head>
<body>
  <h1>Blog Salud · procesador de video</h1>
  <p class="hint">Pega la URL de un video (YouTube, Facebook, Vimeo, X…) o sube un archivo.
  El servicio extrae el audio, lo divide, lo transcribe con Whisper, lo pasa al español
  y redacta el artículo con revisión médica.</p>
  <form id="f">
    <label>URL del video
      <input name="url" type="url" placeholder="https://www.youtube.com/watch?v=…" />
    </label>
    <label>O sube un video
      <input name="file" type="file" accept="video/*,audio/*" />
    </label>
    <label>Imagen de portada (opcional)
      <input name="image" type="file" accept="image/*" />
    </label>
    <button id="b" type="submit">Procesar</button>
  </form>
  <div id="status"></div>
<script>
const f = document.getElementById('f');
const b = document.getElementById('b');
const st = document.getElementById('status');
let timer = null;
f.addEventListener('submit', async (e) => {
  e.preventDefault();
  b.disabled = true;
  st.style.display = 'block';
  st.textContent = 'Enviando…';
  const r = await fetch('/api/jobs', { method: 'POST', body: new FormData(f) });
  const j = await r.json();
  if (!r.ok) { st.textContent = 'Error: ' + (j.detail || r.status); b.disabled = false; return; }
  st.textContent = 'Trabajo ' + j.id + ' en marcha…';
  timer = setInterval(async () => {
    const s = await fetch('/api/jobs/' + j.id).then(x => x.json());
    st.textContent = s.log || '';
    if (s.status !== 'running') {
      clearInterval(timer);
      b.disabled = false;
      if (s.status === 'done' && s.article) {
        st.textContent += '\\n\\n✔ Artículo listo: ' + s.article +
          '\\nDescarga: /api/jobs/' + j.id + '/article';
      }
    }
  }, 2500);
});
</script>
</body>
</html>
"""


def _run_job(job_id: str, args: list[str]) -> None:
    job = JOBS[job_id]
    log_path = job["log_path"]
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.run(
            [sys.executable, "tools/pipeline.py", *args],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )
    text = log_path.read_text(encoding="utf-8")
    job["returncode"] = proc.returncode
    job["status"] = "done" if proc.returncode == 0 else "error"
    m = re.search(r"ARTICULO:\s*(\S+)", text)
    if m:
        job["article"] = m.group(1)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return PAGE


@app.post("/api/jobs")
def create_job(
    url: str = Form(""),
    file: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
):
    if not url and file is None:
        return JSONResponse({"detail": "Proporciona una URL o un archivo."}, status_code=400)

    job_id = uuid.uuid4().hex[:12]
    work = WORK_ROOT / job_id
    work.mkdir(parents=True, exist_ok=True)

    args: list[str] = ["--keep-work", "--work", str(work)]
    if url:
        args += ["--url", url]
    else:
        dest = work / (file.filename or "video.mp4")  # type: ignore[union-attr]
        with open(dest, "wb") as out:
            shutil.copyfileobj(file.file, out)  # type: ignore[union-attr]
        args += ["--file", str(dest)]
    if image is not None:
        img = work / (image.filename or "portada.jpg")
        with open(img, "wb") as out:
            shutil.copyfileobj(image.file, out)
        args += ["--image", str(img)]

    JOBS[job_id] = {
        "status": "running",
        "log_path": work / "log.txt",
        "article": None,
        "returncode": None,
    }
    threading.Thread(target=_run_job, args=(job_id, args), daemon=True).start()
    return {"id": job_id, "status": "running"}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        return JSONResponse({"detail": "Trabajo no encontrado."}, status_code=404)
    log_text = ""
    if job["log_path"].exists():
        lines = job["log_path"].read_text(encoding="utf-8").splitlines()
        log_text = "\n".join(lines[-40:])
    return {
        "id": job_id,
        "status": job["status"],
        "article": job["article"],
        "log": log_text,
    }


@app.get("/api/jobs/{job_id}/article", response_class=PlainTextResponse)
def job_article(job_id: str):
    job = JOBS.get(job_id)
    if not job or not job.get("article"):
        return JSONResponse({"detail": "Artículo no disponible."}, status_code=404)
    path = ROOT / job["article"]
    return path.read_text(encoding="utf-8")
