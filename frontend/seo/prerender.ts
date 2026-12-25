import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import type { Plugin, ResolvedConfig } from "vite";
import { blogPosts } from "../src/content/blogPosts";
import type { BlogPost } from "../src/content/seoTypes";
import { SUBMIT_NEWSLETTER } from "../src/content/submitNewsletter";
import { TOOLS, TOOLS_HUB, type ToolDef } from "../src/content/tools";
import {
  API_ORIGIN,
  type ApiPub,
  type ApiRoundup,
  esc,
  fillShell,
  page,
  type Rendered,
  renderCategory,
  renderPublication,
  renderRoundup,
  renderUnderrated,
  sanitize,
  SITE,
} from "./render";

/**
 * Writes static HTML for the content routes (blog, submit page, tools) after `vite build`. Before this, every
 * /blogs/* URL served the same empty SPA shell with the homepage <title>, and the cross-site links in post CTAs
 * existed only after JavaScript ran. The React app replaces #root on load.
 *
 * Files are <route>.html, not <route>/index.html: Cloudflare Pages serves /blogs/x from blogs/x.html with no
 * redirect, while a folder index 308s to /blogs/x/ and disagrees with the canonical.
 */

const cta = (href?: string, label?: string) => (href && label ? `<p><a href="${esc(href)}">${esc(label)}</a></p>` : "");

const faqLd = (faq: { question: string; answer: string }[]) => ({
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: faq.map((f) => ({ "@type": "Question", name: f.question, acceptedAnswer: { "@type": "Answer", text: f.answer } })),
});

const faqHtml = (faq: { question: string; answer: string }[]) =>
  faq.length
    ? `<section><h2>Frequently asked questions</h2>${faq.map((f) => `<h3>${esc(f.question)}</h3><p>${esc(f.answer)}</p>`).join("")}</section>`
    : "";


const titleFor = (p: string) => {
  const post = blogPosts.find((b) => `/blogs/${b.slug}` === p);
  if (post) return post.title;
  const tool = TOOLS.find((t) => `/tools/${t.slug}` === p);
  if (tool) return tool.heroTitle;
  if (p === SUBMIT_NEWSLETTER.path) return "Submit your newsletter";
  return p;
};

function renderPost(post: BlogPost): Rendered {
  const sections = post.sections
    .map(
      (s) =>
        `<section><h2>${esc(s.heading)}</h2>${s.paragraphs.map((p) => `<p>${esc(p)}</p>`).join("")}${
          s.bullets?.length ? `<ul>${s.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""
        }${cta(s.ctaPath, s.ctaLabel)}</section>`,
    )
    .join("");
  const related = post.relatedPaths.length
    ? `<nav aria-label="Related"><h2>Related</h2><ul>${post.relatedPaths
        .map((p) => `<li><a href="${esc(p)}">${esc(titleFor(p))}</a></li>`)
        .join("")}</ul></nav>`
    : "";
  return {
    path: `/blogs/${post.slug}`,
    title: `${post.title} | BlogHub`,
    description: post.description,
    ogType: "article",
    body: page(
      `<article><p>${esc(post.heroEyebrow)}</p><h1>${esc(post.heroTitle)}</h1><p>${esc(post.heroDescription)}</p><time datetime="${post.publishedAt}">${post.publishedAt}</time>${sections}${faqHtml(post.faq)}</article>${related}`,
    ),
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        headline: post.title,
        description: post.description,
        datePublished: post.publishedAt,
        mainEntityOfPage: `${SITE}/blogs/${post.slug}`,
        publisher: { "@type": "Organization", name: "BlogHub" },
      },
      ...(post.faq.length ? [faqLd(post.faq)] : []),
    ],
  };
}

function renderTool(tool: ToolDef): Rendered {
  const sections = tool.sections
    .map(
      (s) =>
        `<section><h2>${esc(s.heading)}</h2>${s.paragraphs.map((p) => `<p>${esc(p)}</p>`).join("")}${
          s.bullets?.length ? `<ul>${s.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""
        }${cta(s.ctaPath, s.ctaLabel)}</section>`,
    )
    .join("");
  return {
    path: `/tools/${tool.slug}`,
    title: tool.metaTitle,
    description: tool.description,
    body: page(
      `<article><p>${esc(tool.eyebrow)}</p><h1>${esc(tool.heroTitle)}</h1><p>${esc(tool.heroDescription)}</p><p>Sign in free to use the ${esc(
        tool.eyebrow.toLowerCase(),
      )}.</p>${sections}${faqHtml(tool.faq)}</article><nav aria-label="Related"><h2>Keep going</h2><ul>${tool.relatedPaths
        .map((r) => `<li><a href="${esc(r.path)}">${esc(r.label)}</a></li>`)
        .join("")}</ul></nav>`,
    ),
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        name: tool.heroTitle,
        applicationCategory: "UtilitiesApplication",
        operatingSystem: "Web",
        description: tool.description,
        offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
      },
      faqLd(tool.faq),
    ],
  };
}

// ---- DB-backed routes (publications, categories, roundups) -------------------------------------------------
// Fetched from the public API at build time. Each section fails on its own and is logged: the build never fails
// because the API is down. Anything missing here is still served with a 200 by the Pages Function in functions/,
// which renders the same HTML on demand.
const API = process.env.PRERENDER_API_URL ?? API_ORIGIN;

async function api<T>(p: string): Promise<T> {
  let last: unknown;
  for (let attempt = 1; attempt <= 4; attempt++) {
    try {
      const res = await fetch(`${API}/api${p}`, {
        signal: AbortSignal.timeout(20_000),
        headers: { accept: "application/json", "user-agent": "BlogHubPrerender/1.0" },
      });
      if (!res.ok) throw new Error(`${p} -> HTTP ${res.status}`);
      return (await res.json()) as T;
    } catch (e) {
      last = e;
      await new Promise((r) => setTimeout(r, attempt * 750));
    }
  }
  throw last;
}

// A push to main deploys the backend and this frontend at the same time, so the API can be mid-restart (502) when
// the build starts. Wait for it once, up to ~90s, before fetching; the per-request retries above stay short.
async function waitForApi(warn: (m: string) => void) {
  const deadline = Date.now() + 90_000;
  for (let attempt = 1; ; attempt++) {
    try {
      const res = await fetch(`${API}/api/publications/categories`, { signal: AbortSignal.timeout(10_000) });
      if (res.ok) return;
      if (Date.now() > deadline) throw new Error(`HTTP ${res.status}`);
    } catch (e) {
      if (Date.now() > deadline) throw e;
    }
    if (attempt === 1) warn("bloghub-prerender: API not ready, waiting up to 90s");
    await new Promise((r) => setTimeout(r, 5_000));
  }
}

async function section(name: string, warn: (m: string) => void, fn: () => Promise<Rendered[]>): Promise<Rendered[]> {
  try {
    return await fn();
  } catch (e) {
    const err = e as Error & { cause?: unknown };
    warn(`bloghub-prerender: skipped ${name} (${err.message}${err.cause ? `; cause: ${String(err.cause)}` : ""})`);
    return [];
  }
}

async function dynamicRoutes(warn: (m: string) => void): Promise<Rendered[]> {
  try {
    await waitForApi(warn);
  } catch (e) {
    warn(`bloghub-prerender: API unreachable (${(e as Error).message}); DB-backed routes left to functions/`);
    return [];
  }
  const pubs = await section("publications", warn, async () => {
    const all: ApiPub[] = [];
    let cursor: string | undefined;
    do {
      const q = new URLSearchParams({ limit: "50", sort: "newest", ...(cursor ? { cursor } : {}) });
      const res = await api<{ items: ApiPub[]; next_cursor: string | null }>(`/publications?${q}`);
      all.push(...res.items);
      cursor = res.next_cursor ?? undefined;
    } while (cursor && all.length < 5000);
    return all.filter((x) => !x.is_unlisted).map(renderPublication);
  });

  const cats = await section("categories", warn, async () => {
    const out: Rendered[] = [];
    for (const c of await api<string[]>("/publications/categories")) {
      const list = await api<{ items: ApiPub[] }>(`/publications?${new URLSearchParams({ limit: "50", category: c, sort: "ranked_global" })}`);
      if (list.items.length) out.push(renderCategory(c, list.items));
    }
    return out;
  });

  const roundups = await section("roundups", warn, async () => {
    const out: Rendered[] = [];
    for (const r of await api<ApiRoundup[]>("/roundups")) {
      const d = await api<ApiRoundup>(`/roundups/${r.slug}`);
      out.push(renderRoundup(d));
      const u = renderUnderrated(d);
      if (u) out.push(u);
    }
    return out;
  });

  return [...pubs, ...cats, ...roundups];
}

function routes(): Rendered[] {
  const posts = [...blogPosts].sort((a, b) => b.publishedAt.localeCompare(a.publishedAt));
  return [
    {
      path: "/",
      title: "BlogHub: Free Blog & Newsletter Directory",
      description:
        "Submit your blog, newsletter, or Substack to BlogHub's free directory. Get discovered by real readers, drive traffic to your site, and get help with search — no listing fee, no subscriber minimum.",
      body: page(
        `<h1>BlogHub: the free blog and newsletter directory</h1><p>Submit your blog, newsletter, or Substack to BlogHub's free directory. Get discovered by real readers, drive traffic to your site, and get help with search. No listing fee, no subscriber minimum.</p><p><a href="/submit-your-newsletter">Submit your newsletter</a></p><section><h2>Guides for growing a blog or newsletter</h2><ul><li><a href="/blogs/substack-alternatives">Substack alternatives and competitors</a></li><li><a href="/blogs/substack-vs-beehiiv">Substack vs beehiiv</a></li><li><a href="/blogs/best-newsletter-platforms">Best newsletter platforms</a></li><li><a href="/blogs/best-newsletter-directories">Best newsletter directories</a></li><li><a href="/blogs">All guides</a></li></ul></section><section><h2>Browse by category</h2><ul>${["Tech", "Business", "Finance", "Science", "Culture", "Health", "Education", "Design"].map((c) => `<li><a href="/category/${c}">${c} publications</a></li>`).join("")}</ul></section><section><h2>Free tools</h2><ul>${TOOLS.map((t) => `<li><a href="/tools/${t.slug}">${esc(t.heroTitle)}</a></li>`).join("")}</ul></section>`,
      ),
      jsonLd: [
        { "@context": "https://schema.org", "@type": "WebSite", name: "BlogHub", url: SITE },
      ],
    },
    {
      path: "/blogs",
      title: "Blog | BlogHub",
      description: "Guides for growing a blog or newsletter: traffic, directories, Substack growth and repurposing.",
      body: page(
        `<h1>The BlogHub blog</h1>${posts
          .map(
            (p) =>
              `<article><h2><a href="/blogs/${p.slug}">${esc(p.title)}</a></h2><p>${esc(p.description)}</p><time datetime="${p.publishedAt}">${p.publishedAt}</time></article>`,
          )
          .join("")}`,
      ),
    },
    {
      path: SUBMIT_NEWSLETTER.path,
      title: SUBMIT_NEWSLETTER.metaTitle,
      description: SUBMIT_NEWSLETTER.metaDescription,
      body: page(
        `<h1>Submit your newsletter to the BlogHub directory</h1><p>${esc(SUBMIT_NEWSLETTER.metaDescription)}</p>${SUBMIT_NEWSLETTER.benefits
          .map((b) => `<section><h2>${esc(b.title)}</h2><p>${esc(b.body)}</p></section>`)
          .join("")}${faqHtml(SUBMIT_NEWSLETTER.faq)}<ul>${TOOLS.map((t) => `<li><a href="/tools/${t.slug}">${esc(t.heroTitle)}</a></li>`).join("")}</ul>`,
      ),
      jsonLd: [faqLd(SUBMIT_NEWSLETTER.faq)],
    },
    {
      path: TOOLS_HUB.path,
      title: TOOLS_HUB.metaTitle,
      description: TOOLS_HUB.description,
      body: page(
        `<h1>${esc(TOOLS_HUB.heroTitle)}</h1><p>${esc(TOOLS_HUB.heroDescription)}</p><ul>${TOOLS.map(
          (t) => `<li><h2><a href="/tools/${t.slug}">${esc(t.heroTitle)}</a></h2><p>${esc(t.description)}</p></li>`,
        ).join("")}</ul>`,
      ),
    },
    ...TOOLS.map(renderTool),
    ...posts.map(renderPost),
  ];
}

const CLIENT_ONLY_ROUTES = [
  "/dashboard",
  "/profile",
  "/featured-faq",
  "/featured/previous",
  "/admin/approve-claim",
  "/admin/block-claimer",
  "/admin/approve-featured",
];

export function prerenderPlugin(): Plugin {
  let config: ResolvedConfig;
  return {
    name: "bloghub-prerender",
    apply: "build",
    configResolved(c) {
      config = c;
    },
    async closeBundle() {
      const outDir = path.resolve(config.root, config.build.outDir);
      const template = sanitize(await readFile(path.join(outDir, "index.html"), "utf8"));
      if (!template.includes('<div id="root"></div>')) throw new Error("bloghub-prerender: #root not found in index.html");
      const dynamic = await dynamicRoutes((m) => config.logger.warn(m));
      const all = [...routes(), ...dynamic];
      for (const r of all) {
        const html = fillShell(template, r);
        const file = path.join(outDir, r.path === "/" ? "index.html" : `${r.path.slice(1)}.html`);
        await mkdir(path.dirname(file), { recursive: true });
        await writeFile(file, html, "utf8");
      }
      // Client-only routes: Pages can't rewrite to /index.html (see public/_redirects), so emit the app shell as a real
      // file for each, which keeps refreshes and email deep links working. noindex: never in search.
      const shell = template.replace("</head>", '    <meta name="robots" content="noindex" />\n  </head>');
      for (const p of CLIENT_ONLY_ROUTES) {
        const file = path.join(outDir, `${p.slice(1)}.html`);
        await mkdir(path.dirname(file), { recursive: true });
        await writeFile(file, shell, "utf8");
      }
      // 404.html is served with a real 404 status for any URL without a file (new/unprerendered /publications/*,
      // /category/*, roundups). Making it the app shell lets the SPA render those on refresh while crawlers still get 404.
      await writeFile(path.join(outDir, "404.html"), shell, "utf8");
      // Bare shell (no page meta) for functions/, which fills it per request. Kept out of search by _headers.
      await writeFile(path.join(outDir, "app-shell.html"), template, "utf8");
      config.logger.info(`prerendered ${all.length} content routes (${dynamic.length} from the API) +${CLIENT_ONLY_ROUTES.length} app-shell routes`);
    },
  };
}
