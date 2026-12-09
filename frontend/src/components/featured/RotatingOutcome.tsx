import { useEffect, useState } from "react";

/** What a featured run has brought past buyers, cycled through in the stat slots.
 *
 * One list, so the banner and the reach panels never disagree about the numbers.
 */
export const FEATURE_OUTCOMES = [
  { value: "15,000", label: "visitors" },
  { value: "3,000", label: "email sends" },
  { value: "~300", label: "clicks" },
  { value: "~20", label: "new customers" },
  { value: "~50", label: "new subs" },
] as const;

/** Read by screen readers instead of the rotating text. */
export const FEATURE_OUTCOMES_TEXT = FEATURE_OUTCOMES.map((o) => `${o.value} ${o.label}`).join(", ");

const ROTATE_MS = 2400;

export function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!mq) return;
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return reduced;
}

/** Index into FEATURE_OUTCOMES that advances every couple of seconds (held at 0 when
 *  the visitor prefers reduced motion). */
export function useOutcomeIndex() {
  const [index, setIndex] = useState(0);
  const reduced = usePrefersReducedMotion();
  useEffect(() => {
    if (reduced) return;
    const id = setInterval(() => setIndex((i) => (i + 1) % FEATURE_OUTCOMES.length), ROTATE_MS);
    return () => clearInterval(id);
  }, [reduced]);
  return index;
}

/** Inline "15,000 visitors" → "3,000 email sends" → "~300 clicks" → "~20 new customers" → "~50 new subs".
 *
 * Grid-stacked over an invisible sizer holding the widest entry, so surrounding text
 * never reflows mid-rotation.
 */
export function RotatingOutcome({ className = "" }: { className?: string }) {
  const index = useOutcomeIndex();
  const texts = FEATURE_OUTCOMES.map((o) => `${o.value} ${o.label}`);
  const widest = texts.reduce((a, b) => (b.length > a.length ? b : a));
  return (
    <span className={`relative inline-grid overflow-hidden align-bottom ${className}`}>
      <span className="sr-only">{FEATURE_OUTCOMES_TEXT}</span>
      <span className="col-start-1 row-start-1 invisible" aria-hidden="true">
        {widest}
      </span>
      <span
        key={index}
        aria-hidden="true"
        className="col-start-1 row-start-1 text-left animate-word-in motion-reduce:animate-none"
      >
        {texts[index]}
      </span>
    </span>
  );
}
