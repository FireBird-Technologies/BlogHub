/**
 * On-demand rendering for directory URLs that have no prerendered file: publications added after the last build,
 * and every DB-backed page when the build could not reach the API. Without this, Cloudflare Pages answers those
 * URLs with 404.html and a 404 status, so Google drops them even though the SPA shows the page to people.
 *
 * Used by functions/{category,publications,blogs}/[[path]].ts. Static files always win: this runs only after the
 * asset lookup returns 404. Outcomes:
 *   - the item exists           -> 200 with the same head tags and crawler body the prerender writes
 *   - the URL is a stale slug   -> 301 to the canonical path
 *   - the API says it's missing -> the original 404 (SPA shell, real 404 status)
 *   - the API is unreachable    -> 503 + Retry-After, so crawlers come back rather than drop the URL
 */
import {
  API_ORIGIN,
  type ApiPub,
  type ApiRoundup,
  categoryPath,
  fillShell,
  pubPath,
  type Rendered,
  renderCategory,
  renderPublication,
  renderRoundup,
  renderUnderrated,
} from "./render";

export type PagesContext = {
  request: Request;
  env: { ASSETS: { fetch(input: Request | string | URL): Promise<Response> } };
  next(): Promise<Response>;
};

type Resolved = { kind: "page"; page: Rendered } | { kind: "redirect"; to: string } | { kind: "missing" };

class NotFound extends Error {}

async function api<T>(p: string): Promise<T> {
  // Edge-cache API reads for 10 minutes so crawls of many pages don't each hit the origin.
  const init = { headers: { accept: "application/json" }, cf: { cacheTtl: 600, cacheEverything: true } } as RequestInit;
  const res = await fetch(`${API_ORIGIN}/api${p}`, init);
  if (res.status === 404) throw new NotFound(p);
  if (!res.ok) throw new Error(`${p} -> HTTP ${res.status}`);
  return (await res.json()) as T;
}

const SHORT_ID_RE = /([0-9a-f]{8})$/i;

async function resolvePublication(param: string): Promise<Resolved> {
  const m = param.match(SHORT_ID_RE);
  if (!m) return { kind: "missing" };
  const pub = await api<ApiPub>(`/publications/${m[1].toLowerCase()}`);
  if (pub.is_unlisted) return { kind: "missing" };
  const canonical = pubPath(pub);
  if (`/publications/${param}` !== canonical) return { kind: "redirect", to: canonical };
  return { kind: "page", page: renderPublication(pub) };
}

async function resolveCategory(name: string): Promise<Resolved> {
  const q = new URLSearchParams({ limit: "50", category: name, sort: "ranked_global" });
  const list = await api<{ items: ApiPub[] }>(`/publications?${q}`);
  if (!list.items.length) return { kind: "missing" };
  // The API may match the category loosely (case); keep one URL per category.
  const actual = list.items.find((p) => p.category && p.category.toLowerCase() === name.toLowerCase())?.category ?? name;
  if (actual !== name) return { kind: "redirect", to: categoryPath(actual) };
  return { kind: "page", page: renderCategory(name, list.items) };
}

async function resolveRoundup(slug: string, underrated: boolean): Promise<Resolved> {
  const d = await api<ApiRoundup>(`/roundups/${encodeURIComponent(slug)}`);
  const page = underrated ? renderUnderrated(d) : renderRoundup(d);
  return page ? { kind: "page", page } : { kind: "missing" };
}

function resolve(pathname: string): Promise<Resolved> {
  const parts = pathname.split("/").filter(Boolean).map((s) => decodeURIComponent(s));
  const [root, a, b] = parts;
  if (root === "publications" && parts.length === 2) return resolvePublication(a);
  if (root === "category" && parts.length === 2) return resolveCategory(a);
  if (root === "blogs" && parts.length === 2) return resolveRoundup(a, false);
  if (root === "blogs" && parts.length === 3 && b === "underrated") return resolveRoundup(a, true);
  return Promise.resolve({ kind: "missing" });
}

const html = (body: string, status: number, extra: Record<string, string> = {}) =>
  new Response(body, { status, headers: { "content-type": "text/html; charset=utf-8", ...extra } });

export async function serveDirectoryPage(ctx: PagesContext): Promise<Response> {
  const asset = await ctx.next();
  const method = ctx.request.method;
  if (asset.status !== 404 || (method !== "GET" && method !== "HEAD")) return asset;

  const url = new URL(ctx.request.url);
  let resolved: Resolved;
  try {
    resolved = await resolve(url.pathname);
  } catch (e) {
    if (e instanceof NotFound) return asset;
    console.error("bloghub directory render failed", url.pathname, (e as Error).message);
    return html(await asset.text(), 503, { "retry-after": "300", "cache-control": "no-store" });
  }

  if (resolved.kind === "missing") return asset;
  if (resolved.kind === "redirect") return Response.redirect(`${url.origin}${resolved.to}${url.search}`, 301);

  const shell = await ctx.env.ASSETS.fetch(new URL("/app-shell", url.origin));
  if (!shell.ok) {
    console.error("bloghub directory render: app-shell missing", shell.status);
    return html(await asset.text(), 503, { "retry-after": "300", "cache-control": "no-store" });
  }
  return html(fillShell(await shell.text(), resolved.page), 200, { "cache-control": "public, max-age=300" });
}
