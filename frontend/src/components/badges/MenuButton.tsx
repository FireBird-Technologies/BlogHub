import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import ReactDOM from "react-dom";
import { ChevronDown } from "lucide-react";

type Variant = "primary" | "dark" | "outline";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-red-600 text-white hover:bg-red-700 border-red-600",
  dark: "bg-gray-900 text-white hover:bg-gray-800 border-gray-900",
  outline: "bg-white text-gray-800 hover:bg-gray-50 border-gray-200",
};

const GAP = 6;
const EDGE = 16;

/** A button that opens a small dropdown menu. Closes on outside click / Escape, and
 *  `close()` is passed to children so items can dismiss it after acting.
 *
 *  The menu is portalled to <body> with fixed positioning, so cards and rows with
 *  `overflow: hidden` can't clip it. It opens below the trigger, flips above when
 *  there's no room, opens leftward when the trigger is near the right edge, and keeps
 *  a margin from the screen edges. */
export default function MenuButton({
  label,
  icon: Icon,
  variant = "outline",
  defaultOpen = false,
  align = "left",
  iconOnly = false,
  iconSize = 16,
  menuWidth = "w-60",
  children,
}: {
  label: string;
  icon?: ComponentType<{ size?: number; className?: string }>;
  variant?: Variant;
  defaultOpen?: boolean;
  align?: "left" | "right";
  /** Small grey icon button (label becomes the tooltip / aria-label). */
  iconOnly?: boolean;
  iconSize?: number;
  menuWidth?: string;
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const ref = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; origin: string } | null>(null);

  const place = useCallback(() => {
    const trigger = ref.current?.getBoundingClientRect();
    const menu = menuRef.current;
    if (!trigger || !menu) return;
    const { offsetWidth: w, offsetHeight: h } = menu;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    // Prefer the requested side, but flip when it would run off-screen: a trigger near
    // the right edge opens leftward (menu's right edge on the trigger's), and vice versa.
    const fitsRight = trigger.left + w <= vw - EDGE;
    const fitsLeft = trigger.right - w >= EDGE;
    const openLeftward = align === "right" ? fitsLeft || !fitsRight : !fitsRight && fitsLeft;
    let left = openLeftward ? trigger.right - w : trigger.left;
    left = Math.min(Math.max(EDGE, left), vw - w - EDGE);
    let top = trigger.bottom + GAP;
    const above = top + h > vh - EDGE && trigger.top - GAP - h >= EDGE;
    if (above) top = trigger.top - GAP - h;
    setPos({ top, left, origin: `${above ? "bottom" : "top"} ${openLeftward ? "right" : "left"}` });
  }, [align]);

  // Measure after the menu renders (invisible first), then position it.
  useLayoutEffect(() => {
    if (!open) {
      setPos(null);
      return;
    }
    place();
  }, [open, place]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !menuRef.current?.contains(t)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open, place]);

  return (
    <div ref={ref} className="relative">
      {iconOnly ? (
        <button
          type="button"
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label={label}
          title={label}
          onClick={() => setOpen((o) => !o)}
          className={`inline-flex items-center justify-center rounded-lg transition-colors ${
            open ? "bg-gray-100 text-gray-700" : "text-gray-400 hover:bg-gray-100 hover:text-gray-700"
          }`}
          style={{ width: iconSize + 14, height: iconSize + 14 }}
        >
          {Icon && <Icon size={iconSize} />}
        </button>
      ) : (
        <button
          type="button"
          aria-haspopup="menu"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className={`inline-flex w-full items-center justify-center gap-1.5 rounded-lg border px-3.5 py-2 text-sm font-semibold transition-colors ${VARIANTS[variant]}`}
        >
          {Icon && <Icon size={15} />}
          {label}
          <ChevronDown size={14} className={`opacity-70 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      )}
      {open &&
        ReactDOM.createPortal(
          <div
            ref={menuRef}
            role="menu"
            style={{
              position: "fixed",
              top: pos?.top ?? 0,
              left: pos?.left ?? 0,
              visibility: pos ? "visible" : "hidden",
              transformOrigin: pos?.origin,
            }}
            className={`menu-pop gloss z-[60] ${menuWidth} max-w-[calc(100vw-32px)] overflow-hidden rounded-xl p-1.5`}
          >
            {children(() => setOpen(false))}
          </div>,
          document.body,
        )}
    </div>
  );
}

const itemCls =
  "group flex w-full items-center gap-2 rounded-lg px-1.5 py-1.5 text-left text-[13px] font-medium text-gray-700 " +
  "transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:bg-gray-50 focus-visible:outline-none";

/** A menu row: a link (href) or a button (onClick). */
export function MenuItem({
  icon: Icon,
  children,
  href,
  download,
  external,
  onClick,
  hint,
  trailing,
}: {
  icon?: ComponentType<{ size?: number; className?: string }>;
  children: ReactNode;
  href?: string;
  download?: boolean;
  external?: boolean;
  onClick?: () => void;
  hint?: string;
  trailing?: ReactNode;
}) {
  const inner = (
    <>
      {Icon && (
        <span
          className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-gray-50 text-gray-500
                     ring-1 ring-gray-900/5 transition-colors group-hover:bg-white group-hover:text-gray-700"
        >
          <Icon size={13} />
        </span>
      )}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {hint && <span className="shrink-0 text-[11px] font-normal text-gray-400 tabular-nums">{hint}</span>}
      {trailing}
    </>
  );
  if (href) {
    return (
      <a
        role="menuitem"
        href={href}
        download={download || undefined}
        target={external ? "_blank" : undefined}
        rel={external ? "noopener noreferrer" : undefined}
        onClick={onClick}
        className={itemCls}
      >
        {inner}
      </a>
    );
  }
  return (
    <button type="button" role="menuitem" onClick={onClick} className={itemCls}>
      {inner}
    </button>
  );
}

export function MenuDivider() {
  return <div className="mx-1 my-1 h-px bg-gray-100" />;
}

/** Small section heading inside a menu. */
export function MenuLabel({ children }: { children: ReactNode }) {
  return (
    <p className="px-1.5 pt-0.5 pb-1 text-[10px] font-medium uppercase tracking-[0.08em] text-gray-400">{children}</p>
  );
}
