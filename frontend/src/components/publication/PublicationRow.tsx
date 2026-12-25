import { Link, useNavigate } from "react-router-dom";
import { MessageCircle } from "lucide-react";
import type { QueryKey } from "@tanstack/react-query";
import VerificationBadge from "../ui/VerificationBadge";
import VerifiedTick from "../ui/VerifiedTick";
import Avatar from "../ui/Avatar";
import UpvoteButton from "./UpvoteButton";
import type { Badge, Publication } from "../../types/models";
import RowBadgeInline from "../badges/RowBadgeInline";
import { useAuth } from "../../context/AuthContext";
import { publicationPath } from "../../lib/publicationUrl";
import { formatCategoryDisplay } from "../../constants/categories";
import CropImage from "../ui/CropImage";

interface PublicationRowProps {
  publication: Publication;
  queryKey: QueryKey;
  showTopTodayBadge?: boolean;
  /** Override rank badge (e.g. global position on category ranking page). */
  listRank?: number;
  /** Best award to show on the row (above the text). */
  badge?: Badge;
}

export default function PublicationRow({
  publication,
  queryKey,
  showTopTodayBadge,
  listRank,
  badge,
}: PublicationRowProps) {
  const navigate = useNavigate();
  const { user, openLoginModal } = useAuth();
  const {
    id,
    title,
    description,
    image_url,
    image_position,
    image_scale,
    category,
    upvote_count,
    comment_count,
    is_upvoted,
    author,
  } = publication;
  const detailPath = publicationPath(publication);
  const isOwner = !!user && author?.id === user.id;
  const byline = author?.tag ? `@${author.tag}` : author?.name?.split(/\s+/)[0] ?? "Reader";
  const categoryLabel = formatCategoryDisplay(category);

  return (
    <article
      role="button"
      tabIndex={0}
      onClick={() => navigate(detailPath)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          navigate(detailPath);
        }
      }}
      className="group relative flex flex-wrap gap-x-3 gap-y-2 w-full text-left gloss border border-transparent rounded-xl p-2.5 sm:p-3
                 cursor-pointer gloss-hover"
    >
      {showTopTodayBadge && (
        <span
          className="pointer-events-none absolute top-1 left-1 z-20
                     text-[6px] font-semibold uppercase tracking-wide text-amber-800 bg-amber-100
                     border border-amber-200 px-1 py-0.5 rounded-md shadow-md whitespace-nowrap"
        >
          Top today
        </span>
      )}

      {listRank != null && (
        <div
          className="flex-shrink-0 w-8 sm:w-9 h-16 sm:h-20 flex items-center justify-center self-start
                     text-base sm:text-lg font-bold text-gray-900 tabular-nums select-none"
          aria-hidden
        >
          #{listRank}
        </div>
      )}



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

            <h3 className="text-sm font-bold text-gray-900 leading-snug truncate min-w-0">
              {/* A real link so crawlers can follow it; the whole row stays clickable. */}
              <Link to={detailPath} onClick={(e) => e.stopPropagation()} className="hover:underline focus-visible:underline outline-none">
                {title}
              </Link>
            </h3>


            {description && (
              <p className="text-xs text-gray-500 leading-relaxed line-clamp-2">{description}</p>
            )}

            <div className="flex flex-wrap items-center gap-2 mt-auto">
              <Avatar src={author?.avatar_url} name={author?.name} position={author?.avatar_position} scale={author?.avatar_scale} size={20} />
              <span className="text-xs font-medium text-gray-600 truncate">{byline}</span>
            </div>
          </div>
        </div>
      </div>

      <div
        className="flex flex-col items-stretch justify-end sm:justify-center gap-2 flex-shrink-0"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          className="flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-xs font-medium text-gray-500
                     bg-gray-50 border border-gray-200 hover:border-red-200 hover:text-red-600 transition-colors"
          onClick={() => {
            if (!user) {
              openLoginModal();
              return;
            }
            navigate(`${detailPath}#publication-comments`);
          }}
        >
          <MessageCircle size={14} />
          {comment_count ?? 0}
        </button>
        <UpvoteButton
          publicationId={id}
          count={upvote_count}
          isUpvoted={is_upvoted}
          queryKey={queryKey}
        />
      </div>
    </article>
  );
}
