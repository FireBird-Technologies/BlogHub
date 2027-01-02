/** Spray-painted graffiti that celebrates an award: paint splats, drips, doodles and a
 *  "CONGRATS!" tag, sprayed on when it mounts. Decorative only (aria-hidden).
 *  `variant="banner"` is the short strip for the Prizes tab; "hero" sits behind the
 *  medal on the badge page. */

const PAINT = ["#dc1f33", "#f59e0b", "#8b5cf6", "#14b8a6", "#ec4899", "#3b82f6"];

/** Deterministic pseudo-random numbers so the wall looks the same on every render. */
function rng(seed: number) {
  let s = seed;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

/** A spray burst: a soft blob plus a halo of fine overspray dots. */
function Splat({ x, y, r, color, seed }: { x: number; y: number; r: number; color: string; seed: number }) {
  const rand = rng(seed);
  const dots = Array.from({ length: 22 }, () => {
    const a = rand() * Math.PI * 2;
    const d = r * (0.9 + rand() * 1.1);
    return { cx: x + Math.cos(a) * d, cy: y + Math.sin(a) * d, r: 0.6 + rand() * (r / 9) };
  });
  return (
    <g>
      <circle cx={x} cy={y} r={r * 1.35} fill={color} opacity={0.18} filter="url(#gw-soft)" />
      <circle cx={x} cy={y} r={r} fill={color} opacity={0.75} filter="url(#gw-rough)" />
      {dots.map((d, i) => (
        <circle key={i} cx={d.cx} cy={d.cy} r={d.r} fill={color} opacity={0.7} />
      ))}
    </g>
  );
}

/** A paint drip running down from (x, y). */
function Drip({ x, y, len, color }: { x: number; y: number; len: number; color: string }) {
  return (
    <g className="gw-drip" style={{ transformOrigin: `${x}px ${y}px` }}>
      <path d={`M${x - 2.2} ${y} L${x - 1.4} ${y + len} L${x + 1.4} ${y + len} L${x + 2.2} ${y} Z`} fill={color} />
      <circle cx={x} cy={y + len} r={3} fill={color} />
    </g>
  );
}

export default function GraffitiWall({
  variant = "hero",
  tag = "CONGRATS!",
  className = "",
}: {
  variant?: "hero" | "banner";
  tag?: string;
  className?: string;
}) {
  const banner = variant === "banner";
  const W = 600;
  const H = banner ? 120 : 260;
  const rand = rng(banner ? 7 : 42);

  const splats = Array.from({ length: banner ? 7 : 11 }, (_, i) => ({
    x: (W / (banner ? 7 : 11)) * (i + 0.5) + (rand() - 0.5) * 40,
    y: banner ? 18 + rand() * (H - 36) : i % 2 ? 24 + rand() * 50 : H - 30 - rand() * 60,
    r: (banner ? 8 : 12) + rand() * (banner ? 10 : 18),
    color: PAINT[i % PAINT.length],
    seed: 11 + i * 7,
  }));

  const tagY = banner ? H / 2 + 14 : 74;
  const tagSize = banner ? 46 : 58;

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden
      className={`graffiti-wall pointer-events-none select-none ${className}`}
    >
      <defs>
        <filter id="gw-rough">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" />
          <feDisplacementMap in="SourceGraphic" scale="6" />
        </filter>
        <filter id="gw-soft">
          <feGaussianBlur stdDeviation="6" />
        </filter>
        <linearGradient id="gw-fill" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#f59e0b" />
          <stop offset="0.5" stopColor="#ec4899" />
          <stop offset="1" stopColor="#8b5cf6" />
        </linearGradient>
      </defs>

      {/* Background splats, sprayed on one after another. */}
      {splats.map((s, i) => (
        <g key={i} className="gw-spray" style={{ animationDelay: `${i * 70}ms`, transformOrigin: `${s.x}px ${s.y}px` }}>
          <Splat {...s} />
        </g>
      ))}

      {!banner && (
        <>
          {/* Doodles: a crown, stars and a squiggle arrow. */}
          <g className="gw-spray" style={{ animationDelay: "650ms", transformOrigin: "96px 196px" }} fill="none" strokeLinecap="round" strokeLinejoin="round">
            <path d="M70 212 L76 184 L90 200 L100 178 L110 200 L124 184 L130 212 Z" stroke="#f59e0b" strokeWidth={4} fill="#fde68a" opacity={0.9} />
          </g>
          <g className="gw-spray" style={{ animationDelay: "750ms", transformOrigin: "512px 196px" }}>
            <path
              d="M512 172 l7 15 16 2 -12 11 3 16 -14 -8 -14 8 3 -16 -12 -11 16 -2 z"
              fill="#14b8a6"
              stroke="#0f766e"
              strokeWidth={2.5}
              strokeLinejoin="round"
            />
          </g>
          <path
            className="gw-line"
            d="M440 120 q24 -30 48 0 t48 0"
            fill="none"
            stroke="#3b82f6"
            strokeWidth={4}
            strokeLinecap="round"
          />
          <path
            className="gw-line"
            d="M80 126 q20 18 40 0 t40 0"
            fill="none"
            stroke="#ec4899"
            strokeWidth={4}
            strokeLinecap="round"
          />
        </>
      )}

      {/* The tag: thick outline, gradient fill, a highlight, then drips off the letters. */}
      <g className="gw-tag" style={{ transformOrigin: `${W / 2}px ${tagY}px` }}>
        <text
          x={W / 2}
          y={tagY}
          textAnchor="middle"
          fontFamily="'Permanent Marker', 'Marker Felt', 'Comic Sans MS', cursive"
          fontSize={tagSize}
          transform={`rotate(-4 ${W / 2} ${tagY})`}
          stroke="#111827"
          strokeWidth={9}
          strokeLinejoin="round"
          paintOrder="stroke"
          fill="url(#gw-fill)"
          letterSpacing={2}
        >
          {tag}
        </text>
        <text
          x={W / 2 - 2}
          y={tagY - 3}
          textAnchor="middle"
          fontFamily="'Permanent Marker', 'Marker Felt', 'Comic Sans MS', cursive"
          fontSize={tagSize}
          transform={`rotate(-4 ${W / 2} ${tagY})`}
          fill="none"
          stroke="#ffffff"
          strokeWidth={1.4}
          opacity={0.7}
          letterSpacing={2}
        >
          {tag}
        </text>
        <g transform={`rotate(-4 ${W / 2} ${tagY})`}>
          <Drip x={W / 2 - 110} y={tagY + 4} len={banner ? 14 : 22} color="#ec4899" />
          <Drip x={W / 2 - 20} y={tagY + 6} len={banner ? 20 : 32} color="#ec4899" />
          <Drip x={W / 2 + 70} y={tagY + 6} len={banner ? 12 : 18} color="#8b5cf6" />
          <Drip x={W / 2 + 140} y={tagY + 2} len={banner ? 16 : 26} color="#8b5cf6" />
        </g>
      </g>
    </svg>
  );
}
