import type { Badge } from "../../types/models";
import { badgeDescription, badgeHasDateInText, badgePeriodLabel } from "../../lib/badges";
import BadgeEmblem from "./BadgeEmblem";
import BadgeActions from "./BadgeActions";

/** The publication's top award, shown on its page as a compact card. Owners get the
 *  Download ▾ / Share ▾ icons inside it. */
export default function PublicationBadges({
  badges,
  isOwner,
}: {
  badges: Badge[];
  isOwner: boolean;
}) {
  // Only the highest badge (Featured > Month > Day) — the API returns them in that order.
  const top = badges[0];
  if (!top) return null;
  return (
    <section
      aria-label="Award"
      className="gloss flex w-full max-w-md items-center gap-3 rounded-xl py-2 pl-2 pr-3 min-w-0"
    >
      <BadgeEmblem type={top.type} rank={top.rank} size={44} />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold text-gray-900 truncate">{badgeDescription(top)}</span>
        {!badgeHasDateInText(top) && <span className="block text-xs text-gray-500">{badgePeriodLabel(top)}</span>}
      </span>
      {isOwner && (
        <span className="ml-auto pl-2 border-l border-gray-100 shrink-0">
          <BadgeActions badge={top} size="sm" />
        </span>
      )}
    </section>
  );
}
