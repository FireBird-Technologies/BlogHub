export type PublicationId = string;

export interface User {
  id: string;
  email: string;
  name: string;
  tag: string;
  avatar_url: string | null;
  /** CSS object-position for how avatar_url is cropped (e.g. "50% 30%"). */
  avatar_position?: string | null;
  /** Zoom factor for the avatar crop (1 = fit). */
  avatar_scale?: number | null;
  website?: string | null;
  onboarded: boolean;
  /** False once the user has deleted their account (the row is kept for reactivation). */
  is_active?: boolean;
  /** Set by an operator directly in the DB; blocked users cannot sign in. */
  is_blocked?: boolean;
}

export interface SocialLinkOut {
  label: string;
  url: string;
}

/** Publication as returned by list/detail API (JSON). */
export interface Publication {
  id: PublicationId;
  url: string;
  title: string;
  description: string | null;
  image_url: string | null;
  /** CSS object-position for how image_url is cropped in card thumbnails. */
  image_position?: string | null;
  /** Zoom factor for the thumbnail crop (1 = fit). */
  image_scale?: number | null;
  category: string;
  tags: string[];
  additional_links: string[];
  social_links: SocialLinkOut[];
  upvote_count: number;
  comment_count: number;
  rank?: number | null;
  is_upvoted: boolean;
  is_verified: boolean;
  /** Created from an arbitrary link for a featured slot — has no reachable public
   *  detail page, so "View details" should not be offered for it. */
  is_unlisted?: boolean;
  verified_at: string | null;
  my_claim_status: "none" | "pending" | "rejected";
  created_at: string;
  author: User;
  /** Headline award (Featured > Month > Day), included in list responses. */
  badge?: Badge | null;
}

export interface PaginatedPublications {
  items: Publication[];
  next_cursor: string | null;
  total: number;
}

/** Weekly category roundup as returned by the /roundups list endpoint. */
export interface RoundupSummary {
  slug: string;
  title: string;
  category: string;
  week_start: string;
  count: number;
  underrated_count: number;
  created_at: string;
}

/** Single roundup with its publications hydrated.
 *  `publications` is the top picks; `underrated` is the parallel lowest-scored list. */
export interface RoundupDetail extends RoundupSummary {
  publications: Publication[];
  underrated: Publication[];
}

export interface Comment {
  id: string;
  content: string;
  created_at: string;
  parent_id: string | null;
  author: User;
}

/** Scrape endpoint preview payload. */
export interface ScrapeResult {
  url?: string;
  title?: string | null;
  description?: string | null;
  image_url?: string | null;
}

/** Submit / edit draft building blocks. */
export interface PublicationDraft {
  url: string;
  title?: string;
  description?: string;
  image_url?: string;
  image_position?: string | null;
  image_scale?: number | null;
  category?: string;
  tags?: string[];
  additional_links?: string[];
  social_links?: SocialLinkOut[];
}

export interface SocialLinkInput {
  label: string;
  url: string;
}

/** Create (or reuse) an unlisted publication to back a featured slot, from an
 *  arbitrary URL — see `POST /api/publications/from-link`. */
export interface PublicationFromLinkPayload {
  url: string;
  title: string;
  description?: string;
  image_url?: string;
  image_position?: string | null;
  image_scale?: number | null;
  category: string;
  tags?: string[];
}

/** Paid featured slot: a booked date range. Dates are inclusive `YYYY-MM-DD` strings. */
export interface BookedRange {
  start_date: string;
  end_date: string;
  status: "pending" | "paid";
}

export interface FeaturedAvailability {
  booked: BookedRange[];
  /** duration_days -> price in cents, keyed as a string over the wire (e.g. `{ "7": 3000 }`). */
  prices: Record<string, number>;
  min_start_date: string;
  max_start_date: string;
}

/** Everything the renewal modal opens with, from a "your slot ends today" email link. */
export interface RenewalContext {
  publication_id: string;
  publication_title: string;
  publication_image_url: string | null;
  previous_start_date: string;
  previous_end_date: string;
  previous_duration_days: number;
  click_count: number;
  impression_count: number;
  /** The announcement from the previous run, for the author to reuse and edit. */
  email_subject: string;
  email_body: string;
  email_button_text: string;
  /** duration_days -> earliest fully-free start date, or null if nothing fits.
   *  Keyed as a string over the wire, like `prices`. */
  next_available: Record<string, string | null>;
  prices: Record<string, number>;
  min_start_date: string;
  max_start_date: string;
}

export interface ActiveFeature {
  /** Specific featured booking currently being shown. */
  slot_id: string;
  publication: Publication;
  start_date: string;
  end_date: string;
  /** Outbound clicks BlogHub has sent to this publication during its featured run. */
  click_count: number;
  /** Unique viewers who saw the featured card during this run. */
  impression_count: number;
}

/** The announcement email drafted for a featured publication. Needs the author's
 *  approval and the admin's before it is scheduled. */
export interface FeaturedEmail {
  id: string;
  /** The booking this announcement belongs to — a publication may have several. */
  slot_id: string;
  publication_id: string;
  publication_title?: string | null;
  /** The run this announcement is for, used to label it when there is more than one. */
  start_date?: string | null;
  end_date?: string | null;
  subject: string;
  body: string;
  /** Label of the button that links to the publication, e.g. "Read the article". */
  button_text?: string | null;
  author_approved: boolean;
  admin_approved: boolean;
  status: "draft" | "scheduled" | "sending" | "sent" | "cancelled";
  /** A UTC instant: every subscriber receives it at the same moment. */
  scheduled_at?: string | null;
  /** The IANA zone the author picked that time in, so we show it back as they typed it. */
  author_timezone?: string | null;
  sent_at?: string | null;
}

/** The drafted announcement, fetched during checkout before the author pays. */
export interface ComposedEmail {
  subject: string;
  body: string;
  button_text: string;
  suggested_send_at: string;
}

/** One of the author's own featured bookings, so they can track where it stands. */
export interface MyBooking {
  id: string;
  publication_id: string;
  publication_title?: string | null;
  start_date: string;
  end_date: string;
  approval_status: "pending" | "approved" | "rejected";
  is_active: boolean;
  click_count: number;
  impression_count: number;
}

export interface FeatureCheckout {
  checkout_url: string;
  slot_id: string;
  amount_cents: number;
  start_date: string;
  end_date: string;
}

export type BadgeType = "featured" | "day" | "month";

export interface BadgePublication {
  id: string;
  title: string;
  url: string;
  image_url: string | null;
  image_position: string | null;
  image_scale: number | null;
  category: string;
  is_unlisted: boolean;
  author_id: string;
  author_name: string | null;
}

/** An award earned by a publication: Featured, #1 of the Day, or #1–#3 of the Month
 *  in a category. Images and embed snippets are served by the backend. */
export interface Badge {
  id: string;
  type: BadgeType;
  rank: number;
  category: string | null;
  period_start: string; // YYYY-MM-DD
  period_end: string;
  created_at: string;
  eyebrow: string;
  title: string;
  alt: string;
  link_url: string;
  page_url: string;
  png_url: string;
  png_dark_url: string;
  svg_url: string;
  embed_url: string;
  download_url: string;
  width: number;
  height: number;
  embed: { iframe: string; html: string; markdown: string };
  /** Post this link on social media: its preview card is the badge. */
  share_url: string;
  social_png_url: string;
  social_square_png_url: string;
  social_download_url: string;
  social_square_download_url: string;
  /** Pre-written post text (no hashtags or link). */
  caption: string;
  hashtags: string[];
  publication: BadgePublication;
}

export interface CurrentBadges {
  day: Badge | null;
  month_start: string | null;
  month: Badge[];
}

export interface PastFeature {
  slot_id: string;
  publication: Publication;
  start_date: string;
  end_date: string;
  duration_days: number;
  click_count: number;
  is_live: boolean;
  badge_id: string | null;
}

export interface PastFeaturesPage {
  items: PastFeature[];
  total: number;
}
