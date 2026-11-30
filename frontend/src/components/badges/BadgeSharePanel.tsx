import type { Badge } from "../../types/models";
import BadgeImage from "./BadgeImage";
import BadgeActions from "./BadgeActions";

export type PanelSection = "download" | "share" | "embed";

/** Badge page (owner): the share/embed image + the same Download ▾ / Share ▾ actions as everywhere.
 *  `initialOpen` opens a menu straight away (the award email links here with ?open=…). */
export default function BadgeSharePanel({
  badge,
  initialOpen,
}: {
  badge: Badge;
  initialOpen?: PanelSection;
}) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-xs font-medium text-gray-500">Image for sharing &amp; embedding</p>
      <div className="rounded-xl p-6 flex items-center justify-center gap-2 bg-gray-50 ring-1 ring-gray-100">
        <BadgeImage badge={badge} />
        <BadgeActions
          badge={badge}
          size="md"
          openMenu={initialOpen === "download" ? "download" : initialOpen ? "share" : undefined}
        />
      </div>
    </div>
  );
}
