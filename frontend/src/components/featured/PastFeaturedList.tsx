import { Link } from "react-router-dom";
import { CalendarDays, ExternalLink } from "lucide-react";
import type { PastFeature } from "../../types/models";
import { publicationPath } from "../../lib/publicationUrl";
import { formatCategoryDisplay } from "../../constants/categories";
import { dayLabel, rangeStartLabel } from "../../lib/badges";
import CropImage from "../ui/CropImage";
import Avatar from "../ui/Avatar";
import Spinner from "../ui/Spinner";

/** List of publications that have been featured on BlogHub, newest run first. */
export default function PastFeaturedList({
  items,
  isLoading,
}: {
  items: PastFeature[] | undefined;
  isLoading: boolean;
}) {
  if (isLoading) {
    return (
      <div className="flex justify-center py-20">
        <Spinner size={32} />
      </div>
    );
  }
  if (!items?.length) {
    return (
      <p className="py-16 text-center text-sm text-gray-500">
        No publications have been featured yet — yours could be the first.
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-3 list-none p-0 m-0">
      {items.map((f) => {
        const pub = f.publication;
        const byline = pub.author?.tag ? `@${pub.author.tag}` : pub.author?.name?.split(/\s+/)[0] ?? "Reader";
        // Same anatomy as the dashboard's PublicationRow: thumbnail · meta/title/description/
        // byline · a stat column (here the run length instead of comments/upvotes).
        const row = (
          <>
            <div className="flex-shrink-0 w-16 h-16 sm:w-20 sm:h-20 rounded-lg bg-gray-100 overflow-hidden border border-gray-100">
              {pub.image_url ? (
                <CropImage
                  src={pub.image_url}
                  position={pub.image_position}
                  scale={pub.image_scale}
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
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="text-xs font-medium text-gray-400 whitespace-nowrap">
                  {formatCategoryDisplay(pub.category)}
                </span>
                {pub.is_unlisted && <ExternalLink size={12} className="shrink-0 text-gray-400" />}
              </div>
              <h3 className="text-sm font-bold text-gray-900 leading-snug truncate min-w-0">{pub.title}</h3>
              {pub.description && (
                <p className="text-xs text-gray-500 leading-relaxed line-clamp-2">{pub.description}</p>
              )}
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-auto text-xs text-gray-600">
                <span className="inline-flex items-center gap-2 min-w-0">
                  <Avatar
                    src={pub.author?.avatar_url}
                    name={pub.author?.name}
                    position={pub.author?.avatar_position}
                    scale={pub.author?.avatar_scale}
                    size={20}
                  />
                  <span className="font-medium text-gray-600 truncate">{byline}</span>
                </span>
                <span className="text-gray-300" aria-hidden>
                  |
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CalendarDays size={13} className="shrink-0 text-gray-400" />
                  <span>
                    Featured from{" "}
                    <span className="font-semibold text-gray-900">{rangeStartLabel(f.start_date, f.end_date)}</span> to{" "}
                    <span className="font-semibold text-gray-900">{dayLabel(f.end_date)}</span>
                  </span>
                </span>
              </div>
            </div>

            {f.is_live && (
              <span className="self-center flex-shrink-0 rounded-lg bg-red-600 px-2 py-1 text-[11px] font-semibold text-white">
                Live
              </span>
            )}
          </>
        );
        const cls =
          "group relative flex gap-3 w-full text-left gloss border border-transparent rounded-xl p-2.5 sm:p-3 gloss-hover";
        return (
          <li key={f.slot_id}>
            {pub.is_unlisted ? (
              <a href={pub.url} target="_blank" rel="noopener noreferrer" className={cls}>
                {row}
              </a>
            ) : (
              <Link to={publicationPath(pub)} className={cls}>
                {row}
              </Link>
            )}
          </li>
        );
      })}
    </ul>
  );
}
