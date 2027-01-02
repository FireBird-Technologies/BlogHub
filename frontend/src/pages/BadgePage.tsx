import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ExternalLink } from "lucide-react";
import Navbar from "../components/layout/Navbar";
import Spinner from "../components/ui/Spinner";
import BadgeEmblem from "../components/badges/BadgeEmblem";
import BadgeActions from "../components/badges/BadgeActions";
import GraffitiWall from "../components/badges/GraffitiWall";
import NotFound from "./NotFound";
import { useBadge } from "../hooks/useBadges";
import { useAuth } from "../context/AuthContext";
import { useDocumentMeta } from "../hooks/useDocumentMeta";
import { badgeAwardName, badgeDescription, badgeHasDateInText, badgePeriodLabel, badgeTypeLabel } from "../lib/badges";
import type { Badge } from "../types/models";
import { publicationPath } from "../lib/publicationUrl";

/** Public page for one badge (linked from award emails). Owners get share/embed tools. */
/** Type pill colours, matching each medal's frame. */
const TYPE_PILL: Record<Badge["type"], string> = {
  day: "bg-red-50 text-red-700",
  month: "bg-gray-100 text-gray-700",
  featured: "bg-amber-50 text-amber-700",
};

export default function BadgePage() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  // The award email links here with ?open=download|share|embed.
  const openParam = searchParams.get("open");
  const initialOpen: "download" | "share" | "embed" | undefined =
    openParam === "download" || openParam === "share" || openParam === "embed" ? openParam : undefined;
  const { data: badge, isLoading, isError } = useBadge(id);
  const { user, openLoginModal } = useAuth();

  useDocumentMeta({
    title: badge ? `${badge.publication.title} — ${badgeAwardName(badge)} · BlogHub` : "Badge — BlogHub",
    description: badge
      ? `${badge.publication.title} earned ${badgeAwardName(badge)} on BlogHub (${badgePeriodLabel(badge)}).`
      : "A BlogHub award badge.",
    canonicalUrl: `${window.location.origin}/badges/${id ?? ""}`,
    image: badge?.social_png_url ?? null,
    type: "website",
  });

  if (isLoading) {
    return (
      <div className="min-h-screen bg-gray-50">
        <Navbar />
        <div className="flex justify-center py-32">
          <Spinner size={36} />
        </div>
      </div>
    );
  }
  if (isError || !badge) {
    return <NotFound title="Badge not found" message="This badge doesn’t exist or has been removed." />;
  }

  const pub = badge.publication;
  const isOwner = !!user && user.id === pub.author_id;
  const pubHref = pub.is_unlisted ? pub.url : publicationPath(pub);

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <main className="max-w-2xl mx-auto px-4 sm:px-6 py-6 sm:py-10">
        <Link
          to={isOwner ? "/profile?tab=prizes" : "/dashboard"}
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 transition-colors mb-6"
        >
          <ArrowLeft size={15} />
          {isOwner ? "My prizes" : "Back"}
        </Link>

        <div className="gloss rounded-2xl p-5 sm:p-8 flex flex-col gap-6">
          <div className="flex flex-col items-center text-center gap-3 pt-2">
            {/* The owner gets a spray-painted "CONGRATS!" wall; the medal sits on its lower edge. */}
            {isOwner && <GraffitiWall className="block w-full -mb-[18%] sm:-mb-[20%]" />}
            <BadgeEmblem type={badge.type} rank={badge.rank} size={128} />
            <span
              className={`text-[11px] font-semibold uppercase tracking-wider px-2.5 py-1 rounded-full ${TYPE_PILL[badge.type]}`}
            >
              {badgeTypeLabel(badge)}
            </span>
            <div>
              <h1 className="text-xl sm:text-2xl font-bold text-gray-900">{badgeDescription(badge)}</h1>
              {!badgeHasDateInText(badge) && <p className="text-sm text-gray-500 mt-1">{badgePeriodLabel(badge)}</p>}
            </div>
          </div>

          <div className="flex flex-col gap-2">
          {/* Download (owner only) + Share — each opens its menu; ?open=… from the award email opens one on load. */}
          <div className="flex justify-end">
            <BadgeActions
              badge={badge}
              size="md"
              showDownload={isOwner}
              openMenu={
                initialOpen === "download" && isOwner ? "download" : initialOpen ? "share" : undefined
              }
            />
          </div>

          <div className="flex items-center gap-3 rounded-xl bg-white/70 ring-1 ring-gray-100 p-3">
            <div className="min-w-0 flex-1">
              <p className="text-xs text-gray-400">Awarded to</p>
              <p className="text-sm font-semibold text-gray-900 truncate">{pub.title}</p>
            </div>
            {pub.is_unlisted ? (
              <a
                href={pubHref}
                target="_blank"
                rel="nofollow ugc noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:text-red-700"
              >
                Visit <ExternalLink size={12} />
              </a>
            ) : (
              <Link to={pubHref} className="text-xs font-semibold text-red-600 hover:text-red-700">
                View publication
              </Link>
            )}
          </div>
          </div>

          {!isOwner && (
            !user && (
              <p className="text-center text-xs text-gray-500">
                Is this your publication?{" "}
                <button type="button" onClick={openLoginModal} className="text-red-600 underline">
                  Sign in
                </button>{" "}
                to download the badge and get embed codes.
              </p>
            )
          )}
        </div>
      </main>
    </div>
  );
}
