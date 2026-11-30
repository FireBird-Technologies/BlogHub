import type { Badge } from "../../types/models";
import { badgeSummary } from "../../lib/badges";
import BadgeEmblem from "./BadgeEmblem";
import BadgeActions from "./BadgeActions";

/**
 * Award mark for a publication's top line, next to the Verified / Unverified mark: just
 * the medal (its description is the tooltip — the words live in Prizes and on the
 * details page). Owners also get the Download ▾ / Share ▾ icons after it. Not a link.
 */
export default function RowBadgeInline({
  badge,
  isOwner = false,
  className = "",
}: {
  badge: Badge;
  isOwner?: boolean;
  className?: string;
}) {
  const summary = badgeSummary(badge);
  return (
    <div
      // Clicks on the medal or its actions shouldn't open the row's publication.
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
      className={`inline-flex flex-nowrap items-center gap-1 sm:gap-2 min-w-0 cursor-default ${className}`}
    >
      <span title={summary} role="img" aria-label={summary} className="inline-flex shrink-0">
        <BadgeEmblem type={badge.type} rank={badge.rank} size={18} className="h-[16px] w-auto sm:h-[18px]" />
      </span>
      {isOwner && (
        <>
          <span className="text-gray-300 text-[11px] sm:text-xs shrink-0" aria-hidden>
            |
          </span>
          <div className="badge-actions-compact shrink-0" role="group" aria-label="Download or share this badge">
            <BadgeActions badge={badge} size="sm" />
          </div>
        </>
      )}
    </div>
  );
}
