import { Globe, MousePointerClick, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { FEATURE_OUTCOMES, FEATURE_OUTCOMES_TEXT, useOutcomeIndex } from "./RotatingOutcome";
import {
  ESTIMATE_DISCLAIMER,
  FEATURED_REFUND_POLICY_PATH,
  estimatedClicksLabel,
} from "../../lib/featuredCheckout";

/** What the slot actually reaches — the first thing a buyer wants to know, shown on
 *  the Get Featured page.
 *
 * Kept in one place because it is a set of factual claims about the site: two copies
 * would eventually disagree about the numbers, and the wrong one would be the one a
 * buyer read before paying.
 */
interface FeaturedReachProps {
  /** When set, the click figure is the estimate for a run of this length instead of
   *  the flat weekly number — so the panel answers "what do I get for *this* run?". */
  durationDays?: number;
}

export default function FeaturedReach({ durationDays }: FeaturedReachProps) {
  // The outcome tile cycles 15,000 visitors → 3,000 email sends.
  const outcome = FEATURE_OUTCOMES[useOutcomeIndex()];
  const stats = durationDays
    ? [
        {
          icon: MousePointerClick,
          value: estimatedClicksLabel(durationDays),
          label: `estimated clicks over ${durationDays} days ${ESTIMATE_DISCLAIMER}`,
        },
        { icon: Users, value: outcome.value, label: outcome.label, rotating: true },
        { icon: Globe, value: "70% US", label: "plus 20% other developed countries" },
      ]
    : [
        { icon: Users, value: outcome.value, label: outcome.label, rotating: true },
        {
          icon: MousePointerClick,
          value: "50–80",
          label: `estimated clicks per week, from past features ${ESTIMATE_DISCLAIMER}`,
        },
        { icon: Globe, value: "70% US", label: "plus 20% other developed countries" },
      ];

  return (
    <section className="rounded-2xl border border-red-100 bg-red-50/50 p-4 sm:p-5">
      <h3 className="text-sm font-semibold text-gray-900">What the slot reaches</h3>

      <div className="mt-4 grid gap-2 sm:grid-cols-3 sm:gap-3">
        {stats.map(({ icon: Icon, value, label, rotating }, i) => (
          <div
            key={i}
            className="rounded-xl border border-red-100 bg-white p-3"
            aria-label={rotating ? FEATURE_OUTCOMES_TEXT : undefined}
          >
            <Icon size={16} className="text-red-600" />
            <div key={rotating ? label : undefined} className={rotating ? "animate-word-in motion-reduce:animate-none" : undefined}>
              <p className="mt-2 text-xl font-bold tracking-tight text-gray-900">{value}</p>
              <p className="mt-0.5 text-xs text-gray-500">{label}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 flex flex-col gap-3 text-sm text-gray-600">
        <p>
          Based on past features, a featured run has brought around 300 clicks, 20 new customers
          or 50 new subscribers, at roughly 50 to 80 clicks to its site per week {ESTIMATE_DISCLAIMER}.
        </p>
        <p>
          Our traffic is roughly 70% US and another 20% from other developed countries, so
          you&apos;re reaching readers with real purchasing power and a habit of subscribing to
          content they like.
        </p>
        <p className="text-xs text-gray-500">
          These are estimates from past features, not a prediction for your run. What your listing
          earns depends on your title, description and cover image, and we don&apos;t refund runs
          that get fewer clicks than estimated. See the{" "}
          <Link to={FEATURED_REFUND_POLICY_PATH} className="text-red-600 underline hover:text-red-700">
            refund policy
          </Link>
          .
        </p>
      </div>
    </section>
  );
}
