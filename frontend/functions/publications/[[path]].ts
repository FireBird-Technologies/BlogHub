// Serves DB-backed directory URLs that have no prerendered file with a real status code. See seo/edge.ts.
import { serveDirectoryPage, type PagesContext } from "../../seo/edge";

export const onRequest = (ctx: PagesContext) => serveDirectoryPage(ctx);
