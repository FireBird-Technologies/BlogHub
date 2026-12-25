/**
 * HTML rendering shared by the build-time prerender (seo/prerender.ts, Node) and the Cloudflare Pages Function that
 * renders directory pages on demand (functions/, Workers runtime). Keep this file free of Node imports.
 */

export const SITE = "https://bloghub.app";
export const API_ORIGIN = "https://api.bloghub.app";

// The static body is for crawlers and link unfurlers, which read the HTML without
// styling it. Browsers would otherwise flash it as raw, unstyled text until React
// mounts and replaces #root, so it is visually hidden (sr-only style, inline because
// the stylesheet may not have loaded yet) while staying in the DOM and readable by
// crawlers and screen readers.
const VISUALLY_HIDDEN =
  "position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0";

export type Rendered = { path: string; title: string; description: string; body: string; jsonLd?: object[]; ogType?: string };

export type ApiPub = { id: string; title: string; description?: string | null; category?: string; url: string; is_unlisted?: boolean };
export type ApiRoundup = {
  slug: string;
  title: string;
  category: string;
  week_start: string;
  underrated_count: number;
  publications?: ApiPub[];
  underrated?: ApiPub[];
};

export const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const nav = `<header><nav aria-label="Main"><a href="/">BlogHub</a> <a href="/submit-your-newsletter">Submit your newsletter</a> <a href="/blogs">Blog</a> <a href="/tools">Free tools</a></nav></header>`;
const footer = `<footer><nav aria-label="Footer"><a href="/submit-your-newsletter">Submit</a> <a href="/blogs">Blog</a> <a href="/tools">Free tools</a> <a href="/terms">Terms</a> <a href="/privacy">Privacy</a><h2>Also from FireBird</h2><ul><li><a href="https://blog2video.app">Blog2Video: URL to video</a></li><li><a href="https://pdf2vid.com">PDF2Video: document to video</a></li><li><a href="https://notestack.ai">Notestack: research your archive</a></li></ul></nav></footer>`;
export const page = (main: string) => `${nav}<main>${main}</main>${footer}`;

// Must match src/lib/publicationUrl.ts.
const pubSlug = (title: string) =>
  title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60).replace(/-+$/g, "");
export const pubPath = (p: { id: string; title: string }) => {
  const sid = p.id.replace(/-/g, "").slice(0, 8).toLowerCase();
  const slug = pubSlug(p.title);
  return slug ? `/publications/${slug}-${sid}` : `/publications/${sid}`;
};
export const categoryPath = (c: string) => `/category/${encodeURIComponent(c)}`;

const monthLabel = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
const pubList = (pubs: ApiPub[]) =>
  `<ol>${pubs
    .map(
      (p) =>
        `<li><h2><a href="${esc(pubPath(p))}">${esc(p.title)}</a></h2>${p.description ? `<p>${esc(p.description.slice(0, 200))}</p>` : ""}</li>`,
    )
    .join("")}</ol>`;

export function renderPublication(p: ApiPub): Rendered {
  const desc = p.description?.trim() || `Read "${p.title}" on BlogHub.`;
  return {
    path: pubPath(p),
    title: `${p.title} — BlogHub`,
    description: desc.slice(0, 300),
    ogType: "article",
    body: page(
      `<article><h1>${esc(p.title)}</h1><p>${esc(desc)}</p>${
        p.category ? `<p>Category: <a href="${esc(categoryPath(p.category))}">${esc(p.category)}</a></p>` : ""
      }<p><a href="${esc(p.url)}" rel="nofollow ugc noopener">Visit ${esc(p.title)}</a></p></article>`,
    ),
  };
}

export function renderCategory(c: string, items: ApiPub[]): Rendered {
  return {
    path: categoryPath(c),
    title: `${c} publications, ranked — BlogHub`,
    description: `Discover the top-ranked ${c} publications on BlogHub, sorted by community score and updated daily.`,
    body: page(`<h1>${esc(c)}</h1><p>Top-ranked ${esc(c)} publications on BlogHub.</p>${pubList(items.filter((x) => !x.is_unlisted))}`),
  };
}

export function renderRoundup(d: ApiRoundup): Rendered {
  const month = monthLabel(d.week_start);
  return {
    path: `/blogs/${d.slug}`,
    title: `${d.title} — BlogHub`,
    description: `The top ${d.category} blogs on BlogHub for ${month}, ranked by reader upvotes and discussion.`,
    ogType: "article",
    body: page(
      `<h1>${esc(d.title)}</h1>${pubList(d.publications ?? [])}${
        d.underrated?.length ? `<p><a href="/blogs/${d.slug}/underrated">Underrated ${esc(d.category)} blogs for ${month}</a></p>` : ""
      }`,
    ),
  };
}

export function renderUnderrated(d: ApiRoundup): Rendered | null {
  if (!d.underrated?.length) return null;
  const month = monthLabel(d.week_start);
  return {
    path: `/blogs/${d.slug}/underrated`,
    title: `Underrated ${d.category} Blogs — ${month} — BlogHub`,
    description: `Underrated ${d.category} blogs on BlogHub for ${month} — great reads that haven't found their audience yet.`,
    ogType: "article",
    body: page(
      `<h1>Underrated ${esc(d.category)} blogs — ${month}</h1>${pubList(d.underrated)}<p><a href="/blogs/${d.slug}">Top ${esc(d.category)} blogs for ${month}</a></p>`,
    ),
  };
}

/** Strips the homepage meta from the built index.html so each page can add its own. */
export function sanitize(template: string) {
  return template
    .replace(/<title>[\s\S]*?<\/title>\s*/gi, "")
    .replace(/<meta\s+name="description"[\s\S]*?\/>\s*/gi, "")
    .replace(/<meta\s+property="og:(title|description|url|type)"[\s\S]*?\/>\s*/gi, "")
    .replace(/<meta\s+name="twitter:(title|description)"[\s\S]*?\/>\s*/gi, "")
    .replace(/<link\s+rel="canonical"[^>]*>\s*/gi, "");
}

function head(r: Rendered) {
  const url = `${SITE}${r.path}`;
  return [
    `<title>${esc(r.title)}</title>`,
    `<meta name="description" content="${esc(r.description)}" />`,
    `<link rel="canonical" href="${esc(url)}" />`,
    `<meta property="og:type" content="${r.ogType ?? "website"}" />`,
    `<meta property="og:url" content="${esc(url)}" />`,
    `<meta property="og:title" content="${esc(r.title)}" />`,
    `<meta property="og:description" content="${esc(r.description)}" />`,
    `<meta name="twitter:title" content="${esc(r.title)}" />`,
    `<meta name="twitter:description" content="${esc(r.description)}" />`,
    ...(r.jsonLd ?? []).map((ld) => `<script type="application/ld+json">${JSON.stringify(ld).replace(/</g, "\\u003c")}</script>`),
  ].join("\n    ");
}

/** Fills a sanitized app shell with a page's head tags and crawler-readable body. */
export function fillShell(shell: string, r: Rendered) {
  return shell
    .replace("</head>", `    ${head(r)}\n  </head>`)
    .replace('<div id="root"></div>', `<div id="root"><div style="${VISUALLY_HIDDEN}">${r.body}</div></div>`);
}
