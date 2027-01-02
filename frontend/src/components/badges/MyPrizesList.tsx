import { Link } from "react-router-dom";
import { Trophy } from "lucide-react";
import type { Badge } from "../../types/models";
import { badgeDescription, badgeHasDateInText, badgePeriodLabel, badgeSummary } from "../../lib/badges";
import Spinner from "../ui/Spinner";
import { formatCategoryDisplay } from "../../constants/categories";
import BadgeEmblem from "./BadgeEmblem";
import BadgeActions from "./BadgeActions";
import GraffitiWall from "./GraffitiWall";

/** Profile "Prizes" tab: every award on the user's publications, one row each, with
 *  the Download ▾ / Share ▾ actions. */
export default function MyPrizesList({
  badges,
  isLoading,
}: {
  badges: Badge[] | undefined;
  isLoading: boolean;
}) {
  if (isLoading) {
    return (
      <div className="flex justify-center py-24">
        <Spinner size={32} />
      </div>
    );
  }
  if (!badges?.length) {
    return (
      <div className="gloss rounded-2xl p-10 text-center flex flex-col items-center gap-2">
        <Trophy size={28} className="text-gray-300" />
        <p className="text-sm font-semibold text-gray-700">No prizes yet</p>
        <p className="text-xs text-gray-500 max-w-sm">
          Prizes go to the Top Blog of the Day, the top 3 in every category each month,
          and featured publications. When you win one we&apos;ll email it to you.
        </p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
    {/* A spray-painted wall to celebrate the wins. */}
    <div className="gloss rounded-2xl overflow-hidden">
      <GraffitiWall variant="banner" className="block w-full h-24 sm:h-28" />
    </div>
    <ul className="flex flex-col gap-2 list-none p-0 m-0">
      {badges.map((b) => (
        <li key={b.id} className="gloss rounded-xl px-3 py-2.5 sm:px-4 flex items-center gap-3 sm:gap-4 min-w-0">
          <Link to={`/badges/${b.id}`} className="shrink-0" aria-label={badgeSummary(b)}>
            <BadgeEmblem type={b.type} rank={b.rank} size={44} />
          </Link>
          <Link to={`/badges/${b.id}`} className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-gray-900 truncate">
              {badgeDescription(b)}
              {/* Monthly descriptions already carry the category and month. */}
              {b.type === "day" && (
                <span className="text-xs font-normal text-gray-500">
                  <span className="mx-1.5 text-gray-300" aria-hidden>|</span>
                  {badgePeriodLabel(b)}
                </span>
              )}
              {!badgeHasDateInText(b) && (b.category ?? b.publication.category) && (
                <span className="text-xs font-normal text-gray-500">
                  <span className="mx-1.5 text-gray-300" aria-hidden>|</span>
                  {formatCategoryDisplay(b.category ?? b.publication.category)}
                </span>
              )}
            </p>
            <p className="text-xs text-gray-500 truncate">
              {b.publication.title}
              {b.type === "featured" && ` · ${badgePeriodLabel(b)}`}
            </p>
          </Link>
          <BadgeActions badge={b} size="sm" />
        </li>
      ))}
    </ul>
    </div>
  );
}
