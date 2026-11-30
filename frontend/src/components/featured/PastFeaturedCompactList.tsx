import { useState } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import { usePastFeatured } from "../../hooks/useFeatured";
import { publicationPath } from "../../lib/publicationUrl";
import { dayLabel, rangeStartLabel } from "../../lib/badges";
import { formatCategoryDisplay } from "../../constants/categories";
import CropImage from "../ui/CropImage";
import Spinner from "../ui/Spinner";

const PAGE_SIZE = 6;

/** In-modal list of previously featured publications, with a Back button. */
export default function PastFeaturedCompactList({ onBack }: { onBack: () => void }) {
  const [page, setPage] = useState(1);
  const { data, isLoading, isError } = usePastFeatured(page, PAGE_SIZE);
  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700"
        >
          <ArrowLeft size={13} /> Back
        </button>
        {data && (
          <span className="text-xs text-gray-400">
            {data.total} featured run{data.total === 1 ? "" : "s"}
          </span>
        )}
      </div>

      <h3 className="text-sm font-semibold text-gray-900">Previously featured publications</h3>

      {isLoading ? (
        <div className="flex justify-center py-10">
          <Spinner size={26} />
        </div>
      ) : isError ? (
        <p className="py-8 text-center text-sm text-gray-500">Could not load the list. Please try again.</p>
      ) : !data?.items.length ? (
        <p className="py-8 text-center text-sm text-gray-500">
          No publications have been featured yet — yours could be the first.
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-gray-100 rounded-xl ring-1 ring-gray-100 list-none p-0 m-0">
          {data.items.map((f) => {
            const pub = f.publication;
            const href = pub.is_unlisted ? pub.url : publicationPath(pub);
            return (
              <li key={f.slot_id}>
                {/* New tab, so the booking in progress isn't lost. */}
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-3 p-3 hover:bg-gray-50 transition-colors"
                >
                  <div className="w-12 h-12 shrink-0 rounded-lg overflow-hidden bg-red-50 border border-gray-100">
                    {pub.image_url && (
                      <CropImage
                        src={pub.image_url}
                        position={pub.image_position}
                        scale={pub.image_scale}
                        className="w-full h-full"
                      />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-gray-900 leading-snug line-clamp-2 sm:line-clamp-none sm:truncate">
                      {pub.title}
                    </p>
                    {/* Mobile: category and dates on their own lines so nothing is cut off. */}
                    <p className="mt-0.5 text-xs text-gray-500 sm:truncate">
                      <span className="block sm:inline">{formatCategoryDisplay(pub.category)}</span>
                      <span className="hidden sm:inline mx-1.5 text-gray-300" aria-hidden>
                        |
                      </span>
                      <span className="block sm:inline">
                        Featured from{" "}
                        <span className="font-semibold text-gray-900">{rangeStartLabel(f.start_date, f.end_date)}</span>{" "}
                        to <span className="font-semibold text-gray-900">{dayLabel(f.end_date)}</span>
                      </span>
                    </p>
                  </div>
                  {f.is_live ? (
                    <span className="shrink-0 rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-semibold text-white">
                      Live now
                    </span>
                  ) : (
                    <ExternalLink size={14} className="shrink-0 text-gray-300" />
                  )}
                </a>
              </li>
            );
          })}
        </ul>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-3 text-xs text-gray-500">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="inline-flex items-center rounded-md border border-gray-200 p-1.5 disabled:opacity-40 hover:bg-gray-50"
            aria-label="Previous page"
          >
            <ChevronLeft size={14} />
          </button>
          Page {page} of {totalPages}
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="inline-flex items-center rounded-md border border-gray-200 p-1.5 disabled:opacity-40 hover:bg-gray-50"
            aria-label="Next page"
          >
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
