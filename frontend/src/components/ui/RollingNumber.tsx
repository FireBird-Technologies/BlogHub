/** A whole number that rolls to its new value like an odometer: each digit is a 0–9
 *  strip that slides up or down to the right figure, so 120 → 200 spins the hundreds
 *  up one and the tens down two.
 *
 * Digits are lined up by place value from the right. Places the current value doesn't
 * use (the hundreds of "60") shrink to nothing, so the number never shows a leading
 * zero and its width eases between lengths instead of jumping.
 */
const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];

const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

interface RollingNumberProps {
  value: number;
  /** Static text before the digits, such as "$". */
  prefix?: string;
  /** How many digit places to reserve: the length of the largest value it will show. */
  places: number;
  className?: string;
}

export default function RollingNumber({ value, prefix = "", places, className = "" }: RollingNumberProps) {
  const text = String(Math.max(0, Math.round(value)));
  const padded = text.padStart(places, " ");

  return (
    <span className={`inline-flex items-center leading-none tabular-nums ${className}`}>
      <span className="sr-only">
        {prefix}
        {text}
      </span>
      {prefix && (
        <span aria-hidden="true" className="flex h-[1.15em] items-center">
          {prefix}
        </span>
      )}
      {padded.split("").map((char, i) => {
        const used = char !== " ";
        const digit = used ? Number(char) : 0;
        return (
          <span
            key={places - i}
            aria-hidden="true"
            className="relative inline-block h-[1.15em] overflow-hidden motion-reduce:!transition-none"
            style={{
              width: used ? "1ch" : "0ch",
              opacity: used ? 1 : 0,
              transition: `width 500ms ${EASE}, opacity 300ms ${EASE}`,
              maskImage: "linear-gradient(to bottom, transparent, #000 14%, #000 86%, transparent)",
              WebkitMaskImage: "linear-gradient(to bottom, transparent, #000 14%, #000 86%, transparent)",
            }}
          >
            <span
              className="absolute inset-x-0 top-0 flex flex-col motion-reduce:!transition-none"
              style={{
                transform: `translateY(-${digit * 10}%)`,
                transition: `transform 650ms ${EASE}`,
              }}
            >
              {DIGITS.map((n) => (
                <span key={n} className="flex h-[1.15em] items-center justify-center">
                  {n}
                </span>
              ))}
            </span>
          </span>
        );
      })}
    </span>
  );
}
