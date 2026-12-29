import { VanGoghSkySmall } from "./VanGoghSky";
interface ExploreButtonProps {
  href: string;
  label?: string;
  className?: string;
}

/**
 * Starry Night pill (painted sky, swirl, stars and moon) that links out to magicreader.io.
 * Mirrors blog2video's ExploreButton so the sibling navbars match.
 */
export default function ExploreButton({ href, label = "Magic", className = "" }: ExploreButtonProps) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`relative inline-flex items-center overflow-hidden font-semibold text-[#f6efd6] rounded-lg ring-1 ring-[#f4c430]/35 shadow-[0_4px_14px_-6px_rgba(10,24,69,0.9)] transition hover:-translate-y-px hover:ring-[#f4c430]/70 hover:shadow-[0_6px_18px_-6px_rgba(244,196,48,0.55)] ${className}`}
    >
      <VanGoghSkySmall />
      <span className="relative [text-shadow:0_1px_6px_rgba(5,12,38,0.95)]">{label}</span>
    </a>
  );
}
