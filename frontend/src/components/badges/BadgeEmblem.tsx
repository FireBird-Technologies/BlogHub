import type React from "react";
import type { BadgeType } from "../../types/models";

/**
 * Award emblems in the BlogHub gloss style — flat fills only, no gradients. Every award
 * is the same medal (framed hexagon on a ribbon); frame colour, ribbon colour and the
 * mark in the middle tell them apart. Like `.btn-gloss`, the frame has a darker bottom
 * edge and a faint white top lip.
 *  - day:      brand-red frame, graphite ribbon, red star
 *  - month:    gold / silver / bronze frame, graphite ribbon, rank number
 *  - featured: graphite frame with amber rim, amber ribbon, serif "F" (as in the featured banner)
 *
 * Geometry is mirrored in backend/app/helpers/badge_render.py (`_emblem_svg`) —
 * keep the two in sync when changing the artwork.
 */

const GRAPHITE = "#12141B";
const GRAPHITE_EDGE = "#000000";
const RED = "#DC1F33";
const RED_EDGE = "#B91527";
const AMBER = "#F5A40B";
const AMBER_EDGE = "#C87D00";
/** Bold serif "F" (the featured banner's mark) as a path, so it renders the same in
 *  the backend PNGs, which only bundle Geist. Centred on (24, 22). */
const SERIF_F = "17.6,15.5 30.2,15.5 30.5,19.2 29.7,19.2 28.9,17.4 23.2,17.0 23.2,21.4 26.4,21.4 26.9,19.9 27.6,19.9 27.6,24.6 26.9,24.6 26.4,23.1 23.2,23.1 23.2,27.6 25.0,28.0 25.0,28.6 17.6,28.6 17.6,28.0 19.6,27.6 19.6,16.5 17.6,16.1";

const FONT = "Geist, Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif";

/** rank -> [frame, frame edge, ink] */
const MONTH_COLORS: Record<number, [string, string, string]> = {
  1: ["#F5A40B", "#C87D00", "#B86E00"],
  2: ["#C3CBD6", "#7F8A9B", "#4E5868"],
  3: ["#BF7A3F", "#8A4F20", "#7A4318"],
};

const VIEW_W = 48;
const VIEW_H = 56;

function pt(cx: number, cy: number, r: number, deg: number): [number, number] {
  const a = (deg * Math.PI) / 180;
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
}

const fmt = ([x, y]: [number, number]) => `${x.toFixed(2)},${y.toFixed(2)}`;

function star(cx: number, cy: number, r: number): string {
  return Array.from({ length: 10 }, (_, i) => fmt(pt(cx, cy, i % 2 === 0 ? r : r * 0.45, 36 * i - 90))).join(" ");
}

function hexagon(cx: number, cy: number, r: number): string {
  return [-90, -30, 30, 90, 150, 210].map((d) => fmt(pt(cx, cy, r, d))).join(" ");
}

/** The shared medal: ribbon tails, a framed hexagon (bottom edge + top lip) and a white
 *  face holding `children`, centred on (24, 22). `rim` outlines a dark frame so it still
 *  reads on dark backgrounds. */
function Medal({
  frame,
  edge,
  ribbon,
  ribbonEdge,
  rim,
  children,
}: {
  frame: string;
  edge: string;
  ribbon: string;
  ribbonEdge: string;
  rim?: string;
  children: React.ReactNode;
}) {
  return (
    <>
      <polygon points="14.5,31 22,34 18,53 15.5,49.5 11.5,51" fill={ribbon} />
      <polygon points="33.5,31 26,34 30,53 32.5,49.5 36.5,51" fill={ribbonEdge} />
      {rim && (
        <polygon points={hexagon(24, 22.75, 17.5)} fill={rim} stroke={rim} strokeWidth={7} strokeLinejoin="round" />
      )}
      <polygon points={hexagon(24, 23.5, 17.5)} fill={edge} stroke={edge} strokeWidth={4} strokeLinejoin="round" />
      <polygon points={hexagon(24, 22, 17.5)} fill={frame} stroke={frame} strokeWidth={4} strokeLinejoin="round" />
      <polygon points={hexagon(24, 22, 12.5)} fill="#FFFFFF" stroke="#FFFFFF" strokeWidth={2.5} strokeLinejoin="round" />
      <polyline
        points="10.2,13 24,5 37.8,13"
        fill="none"
        stroke="#FFFFFF"
        strokeOpacity={0.45}
        strokeWidth={1.3}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {children}
    </>
  );
}

/** Brand-red frame, graphite ribbon, red star. */
function DayEmblem() {
  return (
    <Medal frame={RED} edge={RED_EDGE} ribbon={GRAPHITE} ribbonEdge={GRAPHITE_EDGE}>
      <polygon points={star(24, 22.6, 8)} fill={RED} stroke={RED} strokeWidth={0.8} strokeLinejoin="round" />
    </Medal>
  );
}

/** Gold / silver / bronze frame, graphite ribbon, rank number. */
function MonthEmblem({ rank }: { rank: number }) {
  const [frame, edge, ink] = MONTH_COLORS[rank] ?? MONTH_COLORS[1];
  return (
    <Medal frame={frame} edge={edge} ribbon={GRAPHITE} ribbonEdge={GRAPHITE_EDGE}>
      <text x={24} y={27.6} textAnchor="middle" fontFamily={FONT} fontWeight={800} fontSize={15} fill={ink}>
        {rank}
      </text>
    </Medal>
  );
}

/** Graphite frame with an amber rim, amber ribbon, golden serif "F". */
function FeaturedEmblem() {
  return (
    <Medal frame={GRAPHITE} edge={GRAPHITE_EDGE} ribbon={AMBER} ribbonEdge={AMBER_EDGE} rim={AMBER}>
      <polygon points={SERIF_F} fill={AMBER} stroke={AMBER} strokeWidth={0.4} strokeLinejoin="round" />
    </Medal>
  );
}

export default function BadgeEmblem({
  type,
  rank = 1,
  size = 36,
  className = "",
  title,
}: {
  type: BadgeType;
  rank?: number;
  /** Display height in px (width follows the 48×56 viewBox). */
  size?: number;
  className?: string;
  title?: string;
}) {
  return (
    <svg
      viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
      height={size}
      width={(size * VIEW_W) / VIEW_H}
      className={`block shrink-0 ${className}`}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      {title && <title>{title}</title>}
      {type === "day" ? <DayEmblem /> : type === "featured" ? <FeaturedEmblem /> : <MonthEmblem rank={rank} />}
    </svg>
  );
}
