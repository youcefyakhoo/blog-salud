// build.js — generador estático del Blog Salud (sin framework).
// Lee content/posts/*.md (con front-matter), renderiza HTML y deja el sitio en dist/.
// Compatible con Cloudflare Pages, Vercel y cualquier alojamiento estático.

import { marked } from "marked";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(ROOT, "dist");
const POSTS_DIR = path.join(ROOT, "content", "posts");
const IMAGES_SRC = path.join(ROOT, "content", "images");
const ASSETS_SRC = path.join(ROOT, "assets");

const SITE = {
  name: "Blog Salud",
  tagline: "Salud clara, basada en evidencia",
  description:
    "Blog de salud en español: artículos revisados a partir de material audiovisual educativo, con fuentes verificables y aviso médico.",
  url: "https://blog-salud.pages.dev",
  lang: "es",
  author: "Equipo Blog Salud",
};

marked.setOptions({ gfm: true });

const esc = (s = "") =>
  String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

function parseFrontMatter(raw) {
  const m = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!m) return { data: {}, body: raw };
  const data = {};
  for (const line of m[1].split(/\r?\n/)) {
    const kv = line.match(/^([A-Za-z0-9_-]+):\s*(.*)$/);
    if (!kv) continue;
    let v = kv[2].trim();
    if (v.startsWith("[") && v.endsWith("]")) {
      v = v
        .slice(1, -1)
        .split(",")
        .map((x) => x.trim().replace(/^["']|["']$/g, ""))
        .filter(Boolean);
    } else {
      v = v.replace(/^["']|["']$/g, "");
    }
    data[kv[1]] = v;
  }
  return { data, body: raw.slice(m[0].length) };
}

function fmtDate(iso) {
  const d = new Date(`${iso}T12:00:00Z`);
  return d.toLocaleDateString("es-ES", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

const readingTime = (text) =>
  Math.max(1, Math.round(text.split(/\s+/).filter(Boolean).length / 200));

function logoSvg() {
  return `<svg class="logo" viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" stroke-width="3"/><path d="M10 25h7l3.2-8.5L25.5 33l4-12 1.8 4H38" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}

function layout({ title, description, body, canonical = "" }) {
  return `<!doctype html>
<html lang="${SITE.lang}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${esc(title)}</title>
  <meta name="description" content="${esc(description)}" />
  ${canonical ? `<link rel="canonical" href="${esc(canonical)}" />` : ""}
  <link rel="alternate" type="application/rss+xml" title="${esc(SITE.name)}" href="/feed.xml" />
  <meta property="og:title" content="${esc(title)}" />
  <meta property="og:description" content="${esc(description)}" />
  <meta property="og:type" content="website" />
  <link rel="stylesheet" href="/assets/css/style.css" />
</head>
<body>
  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="/">${logoSvg()}<span>${esc(SITE.name)}</span></a>
      <nav>
        <a href="/#metodo">El método</a>
        <a href="/#articulos">Artículos</a>
        <a href="/#aviso">Aviso médico</a>
      </nav>
    </div>
  </header>
  <main class="container">
${body}
  </main>
  <footer class="site-footer">
    <div class="container">
      <p><strong>${esc(SITE.name)}</strong> · ${esc(SITE.tagline)}</p>
      <p class="fine">El contenido de este sitio es informativo y no sustituye la consulta con profesionales de la salud. © ${new Date().getFullYear()}</p>
    </div>
  </footer>
</body>
</html>
`;
}

function cardHtml(p) {
  const tags = (p.tags || [])
    .map((t) => `<span class="tag">${esc(t)}</span>`)
    .join("");
  return `    <article class="card">
      <a class="card-media" href="${p.url}"><img src="${p.image}" alt="${esc(p.title)}" loading="lazy" /></a>
      <div class="card-body">
        <div class="card-meta"><time datetime="${p.date}">${fmtDate(p.date)}</time> · ${p.minutes} min de lectura</div>
        <h3><a href="${p.url}">${esc(p.title)}</a></h3>
        <p>${esc(p.description)}</p>
        <div class="tags">${tags}</div>
      </div>
    </article>`;
}

function indexBody(posts) {
  const cards = posts.map(cardHtml).join("\n");
  return `    <section class="hero">
      <div class="hero-text">
        <p class="eyebrow">Blog de salud en español</p>
        <h1>Información de salud clara, basada en evidencia.</h1>
        <p class="lead">Convertimos charlas y videos educativos en artículos completos: transcribimos el audio con Whisper, redactamos en español, añadimos imagen propia y verificamos cada afirmación médica antes de publicar.</p>
        <a class="button" href="#articulos">Ver artículos</a>
      </div>
    </section>

    <section class="method" id="metodo">
      <h2>El método, paso a paso</h2>
      <div class="steps">
        <div class="step"><span class="step-num">1</span><h3>Video o enlace</h3><p>YouTube, Facebook, Vimeo, X y miles de sitios gracias a <code>yt-dlp</code>.</p></div>
        <div class="step"><span class="step-num">2</span><h3>Audio limpio</h3><p><code>ffmpeg</code> extrae el audio y lo divide en trozos listos para Whisper.</p></div>
        <div class="step"><span class="step-num">3</span><h3>Transcripción</h3><p>Whisper transcribe con marcas de tiempo y el texto se traduce o redacta en español neutro.</p></div>
        <div class="step"><span class="step-num">4</span><h3>Artículo revisado</h3><p>Título, resumen, subtítulos, imagen propia y fuentes; una revisión médica verifica el lenguaje y los avisos.</p></div>
      </div>
    </section>

    <section class="articles" id="articulos">
      <h2>Artículos</h2>
      <div class="grid">
${cards || "        <p>Todavía no hay artículos publicados.</p>"}
      </div>
    </section>

    <section class="notice" id="aviso">
      <h2>Aviso médico</h2>
      <p>Todo el contenido de este blog tiene fines <strong>informativos y educativos</strong>. No sustituye el criterio de un profesional de la salud, no constituye un diagnóstico y no reemplaza una consulta presencial. Ante cualquier síntoma o duda, consulta con tu médico o profesional de referencia.</p>
    </section>`;
}

function postBody(p, html) {
  const tags = (p.tags || [])
    .map((t) => `<span class="tag">${esc(t)}</span>`)
    .join("");
  return `    <article class="post">
      <header class="post-header">
        <p class="card-meta"><a class="back" href="/#articulos">← Artículos</a></p>
        <h1>${esc(p.title)}</h1>
        <p class="lead">${esc(p.description)}</p>
        <div class="card-meta"><time datetime="${p.date}">${fmtDate(p.date)}</time> · ${p.minutes} min de lectura · ${esc(SITE.author)}</div>
        <div class="tags">${tags}</div>
      </header>
      <figure class="post-cover"><img src="${p.image}" alt="${esc(p.title)}" /></figure>
      <div class="prose">
${html}
      </div>
    </article>`;
}

function rss(posts) {
  const items = posts
    .map(
      (p) => `    <item>
      <title>${esc(p.title)}</title>
      <link>${SITE.url}${p.url}</link>
      <guid isPermaLink="true">${SITE.url}${p.url}</guid>
      <pubDate>${new Date(`${p.date}T12:00:00Z`).toUTCString()}</pubDate>
      <description>${esc(p.description)}</description>
    </item>`
    )
    .join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>${esc(SITE.name)}</title>
    <link>${SITE.url}/</link>
    <description>${esc(SITE.description)}</description>
    <language>es</language>
${items}
  </channel>
</rss>
`;
}

function sitemap(posts) {
  const urls = ["/", ...posts.map((p) => p.url)]
    .map((u) => `  <url><loc>${SITE.url}${u}</loc></url>`)
    .join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls}
</urlset>
`;
}

function build() {
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });

  const files = fs.existsSync(POSTS_DIR)
    ? fs.readdirSync(POSTS_DIR).filter((f) => f.endsWith(".md")).sort()
    : [];

  const posts = files.map((f) => {
    const raw = fs.readFileSync(path.join(POSTS_DIR, f), "utf8");
    const { data, body } = parseFrontMatter(raw);
    const slug = f.replace(/\.md$/, "").replace(/^\d{4}-\d{2}-\d{2}-/, "");
    const date = data.date || (f.match(/^(\d{4}-\d{2}-\d{2})/) || [])[1] || "1970-01-01";
    return {
      ...data,
      date,
      tags: Array.isArray(data.tags) ? data.tags : [],
      title: data.title || slug,
      description: data.description || "",
      image: data.image || "/images/portada.svg",
      url: `/posts/${slug}/`,
      minutes: readingTime(body),
      html: marked.parse(body),
    };
  });

  posts.sort((a, b) => (a.date < b.date ? 1 : -1));

  // Índice
  fs.writeFileSync(
    path.join(OUT, "index.html"),
    layout({
      title: `${SITE.name} · ${SITE.tagline}`,
      description: SITE.description,
      body: indexBody(posts),
      canonical: `${SITE.url}/`,
    })
  );

  // Artículos
  for (const p of posts) {
    const dir = path.join(OUT, "posts", path.basename(p.url));
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(
      path.join(dir, "index.html"),
      layout({
        title: `${p.title} · ${SITE.name}`,
        description: p.description,
        body: postBody(p, p.html),
        canonical: `${SITE.url}${p.url}`,
      })
    );
  }

  // Imágenes y estáticos
  if (fs.existsSync(IMAGES_SRC)) {
    fs.cpSync(IMAGES_SRC, path.join(OUT, "images"), { recursive: true });
  }
  if (fs.existsSync(ASSETS_SRC)) {
    fs.cpSync(ASSETS_SRC, path.join(OUT, "assets"), { recursive: true });
  }

  // SEO
  fs.writeFileSync(path.join(OUT, "feed.xml"), rss(posts));
  fs.writeFileSync(path.join(OUT, "sitemap.xml"), sitemap(posts));
  fs.writeFileSync(
    path.join(OUT, "robots.txt"),
    `User-agent: *\nAllow: /\nSitemap: ${SITE.url}/sitemap.xml\n`
  );

  console.log(`✔ Sitio generado en dist/ — ${posts.length} artículo(s).`);
}

build();
