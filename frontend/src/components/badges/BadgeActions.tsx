import { useEffect, useRef, useState, type ComponentType } from "react";
import { Check, Code2, Download, ImageIcon, RectangleHorizontal, Share2, Square } from "lucide-react";
import type { Badge } from "../../types/models";
import { copyLink } from "../../lib/inAppBrowser";
import { badgeShareTargets, defaultBadgePost } from "../../lib/badges";
import MenuButton, { MenuDivider, MenuItem, MenuLabel } from "./MenuButton";
import { LinkedInIcon, XIcon } from "./BrandIcons";

type EmbedKey = "iframe" | "html" | "markdown";
const EMBEDS: { key: EmbedKey; label: string }[] = [
  { key: "iframe", label: "iframe" },
  { key: "html", label: "HTML" },
  { key: "markdown", label: "Markdown" },
];

/** Download arrow that only shows on row hover, after the size hint. */
const downloadArrow = (
  <Download size={13} className="shrink-0 text-gray-400 opacity-0 transition-opacity group-hover:opacity-100" />
);

/**
 * The two badge actions used everywhere (rows, cards, Profile → Badges, badge page),
 * matching the award email:
 *  - Download ▾  Badge / Landscape image / Square image
 *  - Share ▾     X · LinkedIn, then Copy iframe / HTML /
 *                Markdown (copies straight to the clipboard — nothing opens)
 */
export default function BadgeActions({
  badge,
  size = "sm",
  showDownload = true,
  openMenu,
}: {
  badge: Badge;
  size?: "sm" | "md";
  showDownload?: boolean;
  /** Open one menu on mount (badge page ?open=…). */
  openMenu?: "download" | "share";
}) {
  const iconSize = size === "md" ? 18 : 15;
  const [copied, setCopied] = useState<EmbedKey | null>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const composers = Object.fromEntries(
    badgeShareTargets(badge, defaultBadgePost(badge)).map((t) => [t.key, t.href]),
  );
  const socials: { key: string; title: string; href: string; Icon: ComponentType<{ size?: number }> }[] = [
    { key: "x", title: "Share on X", href: composers.x, Icon: XIcon },
    { key: "linkedin", title: "Share on LinkedIn", href: composers.linkedin, Icon: LinkedInIcon },
  ];

  const copyEmbed = async (key: EmbedKey) => {
    if (await copyLink(badge.embed[key])) {
      setCopied(key);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(null), 1500);
    }
  };

  return (
    <div
      className="inline-flex items-center gap-0.5"
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
    >
      {showDownload && (
        <MenuButton
          label="Download"
          icon={Download}
          iconOnly
          iconSize={iconSize}
          menuWidth="w-60"
          defaultOpen={openMenu === "download"}
        >
          {(close) => (
            <>
              <MenuLabel>Download</MenuLabel>
              <MenuItem
                icon={ImageIcon}
                href={badge.download_url}
                download
                onClick={close}
                hint="PNG"
                trailing={downloadArrow}
              >
                Badge
              </MenuItem>
              <MenuItem
                icon={RectangleHorizontal}
                href={badge.social_download_url}
                download
                onClick={close}
                hint="1200×630"
                trailing={downloadArrow}
              >
                Landscape
              </MenuItem>
              <MenuItem
                icon={Square}
                href={badge.social_square_download_url}
                download
                onClick={close}
                hint="1080×1080"
                trailing={downloadArrow}
              >
                Square
              </MenuItem>
            </>
          )}
        </MenuButton>
      )}
      <MenuButton
        label="Share"
        icon={Share2}
        iconOnly
        iconSize={iconSize}
        menuWidth="w-44"
        defaultOpen={openMenu === "share"}
      >
        {() => (
          <>
            <MenuLabel>Share</MenuLabel>
            <div className="flex gap-1.5 px-1 pb-1">
              {socials.map(({ key, title, href, Icon }) => (
                <a
                  key={key}
                  href={href}
                  title={title}
                  aria-label={title}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex h-8 w-11 items-center justify-center rounded-md bg-gray-50 ring-1 ring-gray-900/5
                             transition-colors hover:bg-gray-100"
                >
                  <Icon size={15} />
                </a>
              ))}
            </div>
            <MenuDivider />
            <MenuLabel>Embed code</MenuLabel>
            {EMBEDS.map(({ key, label }) => (
              <MenuItem
                key={key}
                icon={copied === key ? Check : Code2}
                onClick={() => void copyEmbed(key)}
                trailing={
                  copied === key ? (
                    <span className="shrink-0 text-[11px] font-medium text-emerald-600">Copied</span>
                  ) : (
                    <span className="shrink-0 text-[11px] text-gray-400 opacity-0 transition-opacity group-hover:opacity-100">
                      Copy
                    </span>
                  )
                }
              >
                {label}
              </MenuItem>
            ))}
          </>
        )}
      </MenuButton>
    </div>
  );
}
