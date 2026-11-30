import type { Badge } from "../../types/models";
import { withTheme } from "../../lib/badges";

/** The real badge image, rendered by the backend — one source of truth for the design.
 *  Badges vary in width (each fits its text), so lists size them by `height`. */
export default function BadgeImage({
  badge,
  theme = "light",
  height,
  className = "",
}: {
  badge: Badge;
  theme?: "light" | "dark";
  /** Display height in px; width follows the badge's own aspect ratio. */
  height?: number;
  className?: string;
}) {
  return (
    <img
      src={withTheme(badge.png_url, theme)}
      alt={badge.alt}
      width={badge.width}
      height={badge.height}
      loading="lazy"
      style={height ? { height, width: "auto" } : undefined}
      className={`block max-w-full ${height ? "object-contain object-left" : "h-auto"} ${className}`}
    />
  );
}
