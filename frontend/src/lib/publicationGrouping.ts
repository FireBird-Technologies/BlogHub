import type { Publication } from "../types/models";
import { addDays, dayInZone, toISODate } from "./dates";

/* Day sections use the viewer's *local* calendar days, matching the backend ranked
 * feed (which groups by the `tz` the hooks send). The "Top Blog of the Day" badge is
 * still awarded per UTC day (backend helpers/badges.py), and a local day straddles two
 * UTC days, so a section can occasionally show two daily medals. That's accepted. */

/** Viewer-local calendar YYYY-MM-DD for grouping. */
export function localDateKey(iso: string | undefined | null): string {
  if (!iso) return "";
  return dayInZone(iso);
}

export function todayKey(): string {
  return toISODate(new Date());
}

export function yesterdayKey(): string {
  return toISODate(addDays(new Date(), -1));
}

/** Section heading for a calendar bucket (dashboard list). */
export function sectionTitleForKey(key: string, todayK: string, yesterdayK: string): string {
  if (key === todayK) return "Today's top Publications";
  if (key === yesterdayK) return "Yesterday's top publications";
  const [y, m, day] = key.split("-").map(Number);
  const date = new Date(y, m - 1, day);
  const formatted = date.toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  return `${formatted}'s top publications`;
}

export function publicationScore(pub: Publication): number {
  return (pub.upvote_count ?? 0) + (pub.comment_count ?? 0);
}

export interface DayGroup {
  key: string;
  items: Publication[];
}

/** Group items by local date key; sort each bucket by score desc, then newest first, id desc. */
export function groupPublicationsByDay(publications: Publication[]): DayGroup[] {
  const map = new Map<string, Publication[]>();
  for (const pub of publications) {
    const key = localDateKey(pub.created_at);
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(pub);
  }
  for (const list of map.values()) {
    list.sort((a, b) => {
      const ds = publicationScore(b) - publicationScore(a);
      if (ds !== 0) return ds;
      // Tie on score: latest publication first.
      const dt = new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      if (dt !== 0) return dt;
      return String(b.id).localeCompare(String(a.id));
    });
  }
  const keys = [...map.keys()].sort((a, b) => b.localeCompare(a));
  return keys.map((key) => ({ key, items: map.get(key)! }));
}
