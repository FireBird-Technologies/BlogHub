import { useCallback, useEffect, useState } from "react";
import ReactDOM from "react-dom";
import { VanGoghSkyLarge } from "../ui/VanGoghSky";
import { useAuth } from "../../context/AuthContext";
import { magicreaderUrl } from "../../lib/blog2video";

/**
 * Global "what's new" modal announcing Magicreader, shown once per real sign-in
 * (never on a reload, which restores the session without signing in). Mirrors
 * blog2video's MarketingDesignerPopup; BlogHub has no plans, so every user sees it.
 *
 * First-time users see the onboarding modal first: the popup waits for
 * `user.onboarded`, which flips when onboarding is completed or skipped, so it
 * opens right as onboarding closes.
 *
 * To announce a new update, edit the UPDATE const below.
 */
const UPDATE = {
  titleLines: ["Meet Magicreader,", "every page painted"],
  intro: "Upload a PDF, DOCX or text file and read it as an illustrated book: every page painted, read aloud by a narrator, with its own music theme.",
  points: [
    "A painting for every page, in one consistent style",
    "Narrators with character, or your own cloned voice",
    "Words that light up as they are read aloud",
    "A music theme composed for each book",
    "Download as EPUB, PDF or an MP4 film",
  ],
  cta: "Magic →",
  href: magicreaderUrl("whats_new_popup"),
  ariaLabel: "What's new: Magicreader",
} as const;

export default function WhatsNewPopup() {
  const { user, justLoggedIn, consumeJustLoggedIn } = useAuth();
  const [show, setShow] = useState(false);

  useEffect(() => {
    // Wait out onboarding; the flag stays set until the user has onboarded.
    if (!user || !justLoggedIn || !user.onboarded) return;
    consumeJustLoggedIn();
    setShow(true);
  }, [user, justLoggedIn, consumeJustLoggedIn]);

  const close = useCallback(() => setShow(false), []);

  useEffect(() => {
    if (!show) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [show, close]);

  if (!show) return null;

  return ReactDOM.createPortal(
    <div className="fixed inset-0 z-[120] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={close} aria-hidden />
      <div
        className="relative rounded-2xl max-w-md w-full overflow-hidden ring-1 ring-[#f4c430]/40"
        style={{ backgroundColor: "#0a1845", boxShadow: "0 0 0 5px rgba(10,24,69,0.6), 0 0 0 6px rgba(244,196,48,0.3), 0 40px 80px -20px rgba(5,12,38,0.8)" }}
        role="dialog"
        aria-modal="true"
        aria-label={UPDATE.ariaLabel}
      >
        {/* Starry Night painted behind the content */}
        <VanGoghSkyLarge />

        {/* "What's new" tag sits above the heading */}
        <div className="relative px-7 pt-9 pb-5">
          <button
            type="button"
            onClick={close}
            className="absolute top-4 right-4 w-7 h-7 flex items-center justify-center rounded-full z-10 bg-[#050c26]/50 text-white/80 hover:bg-[#050c26]/80 hover:text-white transition-colors"
            aria-label="Close"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>

          <span className="inline-flex items-center rounded-full bg-[#f4c430]/15 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#f8e27a] ring-1 ring-[#f4c430]/50">
            What's new
          </span>

          <h2 className="mt-3 font-serif text-[1.7rem] font-bold italic leading-tight text-[#f6efd6] [text-shadow:0_2px_12px_rgba(5,12,38,0.95)]">
            {UPDATE.titleLines.map((line, i) => (
              <span key={line}>
                {line}
                {i < UPDATE.titleLines.length - 1 && <br />}
              </span>
            ))}
          </h2>
        </div>

        {/* Body */}
        <div className="relative px-7 pb-8">
          <p className="text-sm text-[#dfe6f5] leading-relaxed [text-shadow:0_1px_6px_rgba(5,12,38,0.9)]">{UPDATE.intro}</p>

          <ul className="mt-5 space-y-3">
            {UPDATE.points.map((point) => (
              <li key={point} className="flex items-start gap-2.5 text-sm text-[#eef1f8] [text-shadow:0_1px_6px_rgba(5,12,38,0.9)]">
                <span className="mt-0.5 flex-shrink-0 w-5 h-5 rounded-full bg-[#f4c430]/20 ring-1 ring-[#f4c430]/60 flex items-center justify-center">
                  <svg className="w-3 h-3 text-[#f8e27a]" fill="none" stroke="currentColor" strokeWidth={3} viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                  </svg>
                </span>
                {point}
              </li>
            ))}
          </ul>

          <a
            href={UPDATE.href}
            target="_blank"
            rel="noopener noreferrer"
            onClick={close}
            className="mt-8 block w-full py-3 text-center text-sm font-semibold text-[#0a1330] bg-[#f4c430] hover:bg-[#f8d04a] rounded-xl shadow-[0_8px_22px_-8px_rgba(244,196,48,0.8)] transition-all hover:-translate-y-0.5 active:scale-[0.99]"
          >
            {UPDATE.cta}
          </a>
          <button
            type="button"
            onClick={close}
            className="mt-2 w-full py-2 text-xs font-medium text-[#b9c6e4] hover:text-white transition-colors"
          >
            Maybe later
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
