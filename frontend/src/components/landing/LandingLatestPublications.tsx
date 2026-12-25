import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowBigUp, MessageCircle } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { LANDING_PREVIEW_LIMIT, usePublicationsPreviewInfinite } from "../../hooks/usePublications";
import { useActiveFeature } from "../../hooks/useFeatured";
import FeaturedPublicationBanner from "../featured/FeaturedPublicationBanner";
import Avatar from "../ui/Avatar";
import VerifiedTick from "../ui/VerifiedTick";
import VerificationBadge from "../ui/VerificationBadge";
import Spinner from "../ui/Spinner";
import { publicationPath } from "../../lib/publicationUrl";
import { firstSentence } from "../../lib/text";
import { formatCategoryDisplay } from "../../constants/categories";
import {
  groupPublicationsByDay,
  sectionTitleForKey,
  todayKey,
  yesterdayKey,
} from "../../lib/publicationGrouping";
import type { Badge, Publication } from "../../types/models";
import RowBadgeInline from "../badges/RowBadgeInline";
import CropImage from "../ui/CropImage";


/** Dashboard-style row; stats are display-only. The whole card is one click target, and the title is a real link. */
function LandingPreviewRow({
  publication,
  onActivate,
  badge,
  isOwner,
}: {
  publication: Publication;
  onActivate: () => void;
  badge?: Badge;
  isOwner: boolean;
}) {
  const {
    title,
    description,
    image_url,
    image_position,
    image_scale,
    category,
    upvote_count,
    comment_count,
    author,
  } = publication;
  const categoryLabel = formatCategoryDisplay(category);

  return (
    <article
      role="button"
      tabIndex={0}
      onClick={onActivate}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onActivate();
        }
      }}
      className="group relative flex flex-wrap gap-x-3 gap-y-2 w-full text-left gloss border border-transparent rounded-xl p-3 sm:p-4
                 cursor-pointer gloss-hover"
    >

      <div className="flex-1 min-w-0 flex flex-col gap-2">
        <div className="flex gap-3 min-w-0">
          <div className="relative flex-shrink-0 w-16 h-16 sm:w-20 sm:h-20 rounded-lg bg-gray-100 overflow-hidden border border-gray-100">
            {image_url ? (
              <CropImage
                src={image_url}
                position={image_position}
                scale={image_scale}
                className="w-full h-full transition-transform duration-200 group-hover:scale-105"
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center bg-red-50">
                <svg className="w-8 h-8 text-red-200" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={1.5}
                    d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"
                  />
                </svg>
              </div>
            )}
          </div>

          <div className="flex-1 min-w-0 flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 min-w-0">
              <span className="text-xs font-medium text-gray-400 whitespace-nowrap">{categoryLabel}</span>
              <span className="text-gray-300 text-xs" aria-hidden>|</span>
              {publication.is_verified ? (
                <VerifiedTick verifiedAt={publication.verified_at} size={14} className="flex-shrink-0" />
              ) : (
                <VerificationBadge isVerified={false} verifiedAt={publication.verified_at} plain />
              )}
              {badge && (
                <>
                  <span className="text-gray-300 text-xs" aria-hidden>|</span>
                  <RowBadgeInline badge={badge} isOwner={isOwner} />
                </>
              )}
            </div>
            <h3 className="text-sm font-semibold text-gray-900 leading-snug truncate min-w-0">
              {/* A real link so crawlers can follow it; the whole row stays clickable. */}
              <Link to={publicationPath(publication)} onClick={(e) => e.stopPropagation()} className="hover:underline focus-visible:underline outline-none">
                {title}
              </Link>
            </h3>
            {description && (
              <p className="text-xs text-gray-500 leading-relaxed line-clamp-1">{firstSentence(description)}</p>
            )}
            <div className="flex flex-wrap items-center gap-2 mt-auto">
              <Avatar src={author?.avatar_url} name={author?.name} position={author?.avatar_position} scale={author?.avatar_scale} size={18} />
              <span className="text-xs text-gray-500 truncate">
                {author?.tag ? `@${author.tag}` : author?.name}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-col items-stretch justify-end sm:justify-center gap-2 flex-shrink-0 pointer-events-none">
        <div
          className="flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-xs font-medium text-gray-500
                     bg-gray-50 border border-gray-200"
        >
          <MessageCircle size={14} />
          {comment_count ?? 0}
        </div>
        <div
          className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-gray-500
                     bg-gray-50 border border-gray-200"
        >
          <ArrowBigUp width={32} height={16} />
          <span>{upvote_count}</span>
        </div>
      </div>
    </article>
  );
}

export default function LandingLatestPublications() {
  const { user, openLoginModal } = useAuth();
  const navigate = useNavigate();
  const { data, isLoading, isError, fetchNextPage, hasNextPage, isFetchingNextPage } =
    usePublicationsPreviewInfinite(LANDING_PREVIEW_LIMIT, "latest");
  const { data: featured } = useActiveFeature();

  // Pages actually shown. For signed-in users we fetch one page ahead in the
  // background, so "Load more" reveals already-loaded rows instantly.
  const [visiblePages, setVisiblePages] = useState(1);
  const loadedPages = data?.pages.length ?? 0;

  useEffect(() => {
    if (!user || isFetchingNextPage || !hasNextPage) return;
    if (loadedPages > 0 && loadedPages <= visiblePages) fetchNextPage();
  }, [user, loadedPages, visiblePages, hasNextPage, isFetchingNextPage, fetchNextPage]);

  const canShowMore = visiblePages < loadedPages || hasNextPage;
  const waitingForMore = visiblePages >= loadedPages && isFetchingNextPage;

  const handleLoadMore = () => {
    if (!user) {
      openLoginModal();
      return;
    }
    setVisiblePages((n) => n + 1);
  };

  // The featured publication gets its own pinned row above, so keep it out of the
  // day-grouped list rather than showing it twice.
  const allItems = data?.pages.slice(0, visiblePages).flatMap((p) => p.items) ?? [];
  const items = featured
    ? allItems.filter((p) => p.id !== featured.publication.id)
    : allItems;
  const sections = groupPublicationsByDay(items);
  const todayK = todayKey();
  const yesterdayK = yesterdayKey();

  // Listings are public: guests open them too (sign-in is only needed to upvote, comment or submit).
  const handleActivate = (publication: Publication) => {
    navigate(publicationPath(publication));
  };

  return (
    <div className="w-full">
        <div className="mb-6 sm:mb-8 text-center flex flex-col items-center mt-6">
          <h2 className="text-2xl sm:text-3xl lg:text-4xl font-bold tracking-tight text-gray-900">
            Latest publications
          </h2>

          <p className="text-base sm:text-lg text-gray-500 mt-3 mb-5 max-w-2xl">
            A live snapshot of what writers are sharing.
            Open any story to read it, or sign in to comment and add your own.
          </p>
        </div>

        <FeaturedPublicationBanner className="mb-8 sm:mb-10" surface="landing" />

        {isLoading && (
          <div className="flex justify-center py-16">
            <Spinner size={32} />
          </div>
        )}

        {isError && (
          <p className="text-center text-sm text-gray-500 py-12">
            Could not load publications. Refresh the page to try again.
          </p>
        )}

        {!isLoading && !isError && items.length === 0 && (
          <p className="text-center text-sm text-gray-500 py-12">No publications yet. Be the first after you sign in.</p>
        )}

        {!isLoading && !isError && items.length > 0 && (
          <div className="flex flex-col gap-10">
            {sections.map(({ key, items: dayItems }) => (
              <section key={key} className="flex flex-col gap-3">
                <h3 className="text-sm font-bold text-gray-800 border-b border-gray-200 pb-2 text-left">
                  {sectionTitleForKey(key, todayK, yesterdayK)}
                  <span className="font-normal text-gray-400 ml-2">({dayItems.length})</span>
                </h3>
                <ul className="flex flex-col gap-3 list-none p-0 m-0">
                  {dayItems.map((pub) => (
                    <li key={pub.id}>
                      <LandingPreviewRow
                        publication={pub}
                        onActivate={() => handleActivate(pub)}
                        badge={pub.badge ?? undefined}
                        isOwner={!!user && pub.author?.id === user.id}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            ))}

            {canShowMore && (
              <div className="flex justify-center pt-2">
                <button
                  type="button"
                  onClick={handleLoadMore}
                  disabled={waitingForMore}
                  className="inline-flex items-center gap-2 px-6 py-2.5 rounded-full btn-soft
                             text-sm font-semibold text-gray-700
                             hover:text-gray-900 disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  {waitingForMore ? (
                    <>
                      <Spinner size={16} />
                      Loading…
                    </>
                  ) : (
                    "Load more Publications"
                  )}
                </button>
              </div>
            )}
          </div>
        )}
    </div>
  );
}
