import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Award, BarChart3, Mail, Star } from "lucide-react";
import LegalPageLayout, { LegalSection } from "../components/legal/LegalPageLayout";
import { useAuth } from "../context/AuthContext";
import {
  type FeatureDuration,
  POST_LOGIN_PATH_KEY,
  ESTIMATE_DISCLAIMER,
  FEATURED_REFUND_POLICY_PATH,
  estimatedClicksLabel,
  featureDashboardPath,
} from "../lib/featuredCheckout";
import { LEGAL } from "../constants/legal";
import RollingNumber from "../components/ui/RollingNumber";

type Section = "pricing" | "faqs";

const linkClass =
  "text-base sm:text-lg font-semibold text-red-600 underline underline-offset-2 transition-colors hover:text-red-700";

function SectionLinks({
  section,
  onSection,
}: {
  section: Section;
  onSection: (s: Section) => void;
}) {
  const other: Section = section === "pricing" ? "faqs" : "pricing";
  const label = other === "pricing" ? "Pricing" : "FAQs";

  return (
    <div className="flex items-center sm:flex-shrink-0">
      <button type="button" onClick={() => onSection(other)} className={linkClass}>
        {label}
      </button>
    </div>
  );
}

/** The three runs, in slider order. The slider opens on the 30-day run. */
const PACKAGES = [
  { durationDays: 7 as FeatureDuration, price: 60, label: "Launch week" },
  { durationDays: 14 as FeatureDuration, price: 120, label: "Campaign" },
  { durationDays: 30 as FeatureDuration, price: 200, label: "Best value" },
] as const;

const PROPOSITION = [
  {
    icon: Star,
    title: "Premium placement on the landing page",
    body: "Your publication sits at the top of the home page and dashboard, where ~15,000 visitors come every month. It's the only featured listing during your run.",
  },
  {
    icon: Mail,
    title: "An email to every BlogHub user",
    body: "Tell our users what you do in your own words. You write it with a custom call to action and pick the send time before paying, and our team approves it before it goes out.",
  },
  {
    icon: Award,
    title: "A permanent spot on Previous Featured",
    body: "Once your run ends you stay listed on the previous featured page, a lasting trust signal for anyone checking you out.",
  },
  {
    icon: BarChart3,
    title: "Run-level analytics",
    body: "Clicks and unique impressions on your profile, plus UTM-tagged links for your own analytics.",
  },
] as const;

/** Whole-percent saving on the daily price against the 7-day run (0 when none). */
function dailySaving(pkg: (typeof PACKAGES)[number]): number {
  const base = PACKAGES[0].price / PACKAGES[0].durationDays;
  return Math.round((1 - pkg.price / pkg.durationDays / base) * 100);
}

/** Thumb diameter of .featured-range, in px; keep in step with index.css. */
const THUMB_PX = 22;

/** The track starts and ends just past the first and last marks (half a 6px mark
 *  beyond the thumb's centre), so nothing sticks out beyond the end stops. */
const TRACK_INSET_PX = THUMB_PX / 2 - 3;

/** Where stop `i` sits along the slider: the thumb's centre, which runs from half a
 *  thumb in from the left edge to half a thumb in from the right. */
function stopPosition(i: number): string {
  const t = i / (PACKAGES.length - 1);
  return `calc(${THUMB_PX / 2}px + ${t} * (100% - ${THUMB_PX}px))`;
}

function PricingContent() {
  const navigate = useNavigate();
  const { user, openLoginModal } = useAuth();
  // `pos` is the thumb's continuous position (0 = 7 days … 2 = 30 days). Dragging moves
  // it freely; letting go, clicking a label or pressing an arrow glides it onto the
  // nearest stop with a small overshoot. The run on offer is whichever stop is nearest.
  const [pos, setPos] = useState(PACKAGES.length - 1);
  const index = Math.round(pos);
  const pkg = PACKAGES[index];
  const posRef = useRef(pos);
  posRef.current = pos;
  const frame = useRef<number | null>(null);

  const stopGlide = () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
  };
  useEffect(() => stopGlide, []);

  const glideTo = (target: number) => {
    stopGlide();
    const from = posRef.current;
    if (Math.abs(from - target) < 0.001) return setPos(target);
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return setPos(target);
    const start = performance.now();
    const duration = 420;
    // easeOutBack: runs a touch past the stop, then settles on it.
    const ease = (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;
    const tick = (now: number) => {
      const t = Math.min((now - start) / duration, 1);
      const max = PACKAGES.length - 1;
      setPos(Math.min(Math.max(from + (target - from) * ease(t), 0), max));
      frame.current = t < 1 ? requestAnimationFrame(tick) : null;
    };
    frame.current = requestAnimationFrame(tick);
  };
  const settle = () => glideTo(Math.round(posRef.current));

  const startPackage = (durationDays: FeatureDuration) => {
    const path = featureDashboardPath(durationDays);
    if (user) {
      navigate(path);
      return;
    }
    try {
      sessionStorage.setItem(POST_LOGIN_PATH_KEY, path);
    } catch {
      /* private mode */
    }
    openLoginModal();
  };

  return (
    <div className="flex flex-col gap-6">
      <article className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-6 flex items-end justify-between gap-3">
          <div>
            <div key={pkg.label} className="flex animate-word-in items-center gap-2 motion-reduce:animate-none">
              <span className="rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-600">
                {pkg.label}
              </span>
              <span className="text-xs font-medium text-gray-500 tabular-nums">
                ${(pkg.price / pkg.durationDays).toFixed(2)}/day
              </span>
            </div>
            <p key={pkg.durationDays} className="mt-2 animate-word-in text-xs text-gray-500 motion-reduce:animate-none">
              {estimatedClicksLabel(pkg.durationDays)} estimated clicks to your site*
            </p>
          </div>
          <div className="text-right">
            <p className="text-4xl font-bold tracking-tight text-gray-900 tabular-nums">
              <RollingNumber value={pkg.price} prefix="$" places={3} />
              <span className="ml-1 text-sm font-medium text-gray-400">/ {pkg.durationDays} days</span>
            </p>
            <p
              key={pkg.durationDays}
              className="mt-1 flex animate-word-in items-center justify-end gap-1.5 text-xs font-medium text-gray-500 tabular-nums motion-reduce:animate-none"
            >
              {dailySaving(pkg) > 0 && (
                <span className="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                  Save {dailySaving(pkg)}%
                </span>
              )}
              ${(pkg.price / pkg.durationDays).toFixed(2)} per day
            </p>
          </div>
        </div>

        {/* Run-length slider. A native range input (keyboard and screen readers come
            free), restyled in index.css as .featured-range. The stop labels sit under the
            thumb's centre, which is inset by half the thumb's width at each end. */}
        <div>
          <div className="flex items-center justify-between text-xs font-medium">
            <span className="uppercase tracking-wide text-gray-400">Run length</span>
            <span className="text-gray-900">{pkg.durationDays} days</span>
          </div>
          <div className="relative mt-3">
            {/* Track, red fill and the three stop marks, drawn behind the input; the
                input itself paints only its thumb. */}
            <div
              className="pointer-events-none absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-gray-200"
              style={{ left: TRACK_INSET_PX, right: TRACK_INSET_PX }}
            />
            <div
              className="pointer-events-none absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-gradient-to-r from-red-500 to-red-600"
              style={{
                left: TRACK_INSET_PX,
                width: `calc(${THUMB_PX / 2 - TRACK_INSET_PX}px + ${pos / (PACKAGES.length - 1)} * (100% - ${THUMB_PX}px))`,
              }}
            />
            {PACKAGES.map((p, i) => (
              <span
                key={p.durationDays}
                aria-hidden="true"
                className={`pointer-events-none absolute top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full
                            transition-colors duration-200 ${
                              i <= pos + 0.001 ? "bg-white/70" : "bg-gray-400/70"
                            }`}
                style={{ left: stopPosition(i) }}
              />
            ))}
          <input
            type="range"
            min={0}
            max={PACKAGES.length - 1}
            step={0.001}
            value={pos}
            onChange={(e) => {
              stopGlide();
              // Magnetic stops: near a mark, the thumb locks onto it.
              const v = Number(e.target.value);
              const nearest = Math.round(v);
              setPos(Math.abs(v - nearest) < 0.15 ? nearest : v);
            }}
            onPointerDown={() => {
              // Snap on release even when the pointer is let go off the slider.
              window.addEventListener("pointerup", settle, { once: true });
            }}
            onTouchEnd={settle}
            onKeyUp={settle}
            onBlur={settle}
            onKeyDown={(e) => {
              const step =
                e.key === "ArrowRight" || e.key === "ArrowUp"
                  ? 1
                  : e.key === "ArrowLeft" || e.key === "ArrowDown"
                    ? -1
                    : e.key === "Home"
                      ? -PACKAGES.length
                      : e.key === "End"
                        ? PACKAGES.length
                        : 0;
              if (!step) return;
              e.preventDefault();
              glideTo(Math.min(Math.max(index + step, 0), PACKAGES.length - 1));
            }}
            aria-label="Run length"
            aria-valuetext={`${pkg.durationDays} days, $${pkg.price}`}
            className="featured-range relative z-10"
          />
          </div>
          <div className="relative mt-1.5 h-4">
            {PACKAGES.map((p, i) => (
              <button
                key={p.durationDays}
                type="button"
                tabIndex={-1}
                onClick={() => glideTo(i)}
                className={`absolute -translate-x-1/2 whitespace-nowrap text-[11px] font-medium transition-colors ${
                  i === index ? "text-red-600" : "text-gray-400 hover:text-gray-600"
                }`}
                style={{ left: stopPosition(i) }}
              >
                {p.durationDays}d
              </button>
            ))}
          </div>
        </div>

        <ul className="mt-6 flex flex-col gap-4 border-t border-gray-100 pt-5">
          {PROPOSITION.map(({ icon: Icon, title, body }) => (
            <li key={title} className="flex gap-3">
              <Icon size={18} className="mt-0.5 flex-shrink-0 text-red-600" />
              <div>
                <p className="text-sm font-semibold text-gray-900">{title}</p>
                <p className="mt-0.5 text-sm text-gray-600">{body}</p>
              </div>
            </li>
          ))}
        </ul>

        <button
          type="button"
          onClick={() => startPackage(pkg.durationDays)}
          className="group mt-6 flex h-11 w-full items-center justify-center gap-2 rounded-full bg-red-600
                     text-sm font-semibold text-white
                     transition-colors duration-200 hover:bg-red-700
                     active:scale-[0.99] focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
        >
          Get featured
          <ArrowRight size={16} className="transition-transform duration-200 group-hover:translate-x-0.5" />
        </button>
      </article>

      <p className="text-xs text-gray-500">
        *{ESTIMATE_DISCLAIMER.slice(1, -1)}, not guaranteed. One payment, no subscription, no
        auto-renewal; promotion codes go on the Stripe checkout page. Keep in mind our{" "}
        <Link to="/terms" className="text-red-600 underline hover:text-red-700">
          Terms of Service
        </Link>{" "}
        and{" "}
        <Link to={FEATURED_REFUND_POLICY_PATH} className="text-red-600 underline hover:text-red-700">
          refund policy
        </Link>
        .
      </p>
    </div>
  );
}

function FaqContent() {
  return (
    <>
      <LegalSection title="What is it?">
        <p>
          One paid slot at the top of {LEGAL.siteName}. Your publication sits in a highlighted card
          on the home page and the dashboard, above everything else.
        </p>
        <p>
          Only one publication is featured at a time. You&apos;re not sharing the space, and we take
          your publication out of the list underneath so it isn&apos;t shown twice.
        </p>
      </LegalSection>

      <LegalSection title="How much traffic does it get?">
        <p>
          Around 15,000 people visit {LEGAL.siteName} every month. Based on past features, a
          featured run brings roughly 50 to 80 clicks to its site per week {ESTIMATE_DISCLAIMER}.
        </p>
        <p>
          Our traffic is roughly 70% US and another 20% from other developed countries, so
          you&apos;re reaching readers with real purchasing power and a habit of subscribing to
          content they like.
        </p>
        <p>
          These are past figures, not a prediction for your run. What your listing earns depends on
          your title, description and cover image. We don&apos;t refund a run because it got fewer
          clicks than estimated.
        </p>
      </LegalSection>

      <LegalSection title="What does it cost?">
        <p>
          $60 for 7 days, $120 for 14 days, or $200 for 30 days. One payment, no subscription,
          nothing renews. When your run is up the slot opens again.
        </p>
        <p>
          If you have a promotion code, there&apos;s a field for it on the Stripe checkout page.
        </p>
      </LegalSection>

      <LegalSection title="How do I book?">
        <p>
          Hit <strong>Get featured</strong> on the card at the top of the home page or dashboard, or
          go to your profile and click <strong>Feature your publication</strong>.
        </p>
        <p>
          Pick a start date, pick which of your publications to feature, and pay through Stripe. Days
          someone else has already booked are greyed out. So are start dates that would run into a
          booked week, since a run has to fit into free days end to end.
        </p>
        <p>Payment is handled by Stripe. We never see your card details.</p>
      </LegalSection>

      <LegalSection title="Can someone take my dates while I'm paying?">
        <p>
          No. Your dates are held for 30 minutes the moment you start checkout, and nobody else can
          book them in that window. Walk away without paying and the hold lapses.
        </p>
      </LegalSection>

      <LegalSection title="How far ahead can I book?">
        <p>Up to 180 days. The calendar shows what&apos;s free, so you can line a run up with a launch.</p>
      </LegalSection>

      <LegalSection title="When does it go live?">
        <p>
          We review every booking before it goes on the site. Paying reserves your dates; it
          doesn&apos;t publish the listing. We&apos;re usually quick about it, and you&apos;ll get an
          email when it&apos;s approved.
        </p>
        <p>
          After that it goes live on your start date, or right away if your run has already started.
          It comes down on its own when the last day is over.
        </p>
        <p>
          If we can&apos;t approve a booking, you get a full refund within a maximum of 60 days of
          our decision. You don&apos;t need to ask for it.
        </p>
      </LegalSection>

      <LegalSection title="The announcement email">
        <p>
          The booking flow has an email announcement step before you pay. You write a short email about
          your publication for {LEGAL.siteName} subscribers — the subject, the message, and a
          custom call-to-action button — and choose when it should send, any day within your featured run. Our team
          approves it before it goes out.
        </p>
        <p>
          When you complete payment, that version is saved and finalised from your side. You can
          still open it from the envelope on your publication&apos;s card in your profile, but it
          is read-only after checkout.
        </p>
        <p>
          Your copy is final once you pay. Our team then reviews the booking and the email, and the
          email sends at the time you picked once both are approved.
        </p>
      </LegalSection>

      <LegalSection title="What do I actually get?">
        <p>
          Your title, description, cover image and byline in front of everyone who lands on{" "}
          {LEGAL.siteName}, signed in or not.
        </p>
        <p>
          You also get run-level analytics: unique impressions for people who saw the featured card,
          and clicks on the featured card while your publication is live in the slot.
        </p>
        <p>
          While you&apos;re featured we also tag the links on your publication page with{" "}
          <code>utm_source=bloghub</code> and <code>utm_campaign=featured</code>, so the traffic
          shows up in your own analytics.
        </p>
      </LegalSection>

      <LegalSection title="Can I book more than one run?">
        <p>
          Yes. Book as many as you want, for any publications you own. Each run features one
          publication, and runs can&apos;t overlap, because only one publication is featured at a
          time.
        </p>
      </LegalSection>

      <LegalSection title="Refunds">
        <p>
          You get a full refund if we don&apos;t approve your booking, issued within a maximum of 60
          days of our decision. You also get a full refund if you ask us to cancel before your
          run&apos;s start date.
        </p>
        <p>
          If your publication isn&apos;t shown in the slot for part of your run because of a fault
          on our side, we extend your run by the days you lost or refund those days, whichever you
          prefer.
        </p>
        <p>
          <strong>
            We don&apos;t give refunds because a run got fewer clicks, impressions or sign-ups than
            estimated.
          </strong>{" "}
          The click figures we show are estimates only, not guaranteed. Once a run has started,
          cancelling it doesn&apos;t refund the remaining days.
        </p>
        <p>
          To ask for a refund, email us with the address you paid with and your run dates. The
          full policy is in section 10 of our{" "}
          <Link to={FEATURED_REFUND_POLICY_PATH} className="text-red-600 underline hover:text-red-700">
            Terms of Service
          </Link>
          .
        </p>
      </LegalSection>

      <LegalSection title="Anything else">
        <p>
          Email{" "}
          <a
            href={`mailto:${LEGAL.contactEmail}`}
            className="text-red-600 underline hover:text-red-700"
          >
            {LEGAL.contactEmail}
          </a>
          , or use the <strong>Contact support</strong> link above the featured card.
        </p>
      </LegalSection>
    </>
  );
}

export default function FeaturedFaq() {
  const [section, setSection] = useState<Section>("pricing");

  return (
    <LegalPageLayout
      title="Featured Publication"
      description={`How the paid featured slot works on ${LEGAL.siteName} — pricing, scheduling, availability, and what you get.`}
      canonicalPath="/featured-faq"
      showLastUpdated={false}
      headerRight={<SectionLinks section={section} onSection={setSection} />}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-lg font-semibold text-gray-900">
          {section === "pricing" ? "Pricing" : "FAQs"}
        </h2>
        <Link to="/featured/previous" className={linkClass}>
          Featured Previously
        </Link>
      </div>

      {section === "pricing" ? <PricingContent /> : <FaqContent />}
    </LegalPageLayout>
  );
}
