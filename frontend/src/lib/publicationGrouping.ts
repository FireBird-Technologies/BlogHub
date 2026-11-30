import type { Publication } from "../types/models";

/* Day sections use UTC calendar days — the same days the "Top Blog of the Day" badge is
 * awarded for (backend helpers/badges.py), so each section holds at most one daily
 * winner. A viewer's local day would straddle two UTC days and show two medals in one
 * section and none in the next. */

/** UTC calendar YYYY-MM-DD for grouping. */
export function utcDateKey(iso: string | undefined | null): string {
  if (!iso) return "";
  return new Date(iso).toISOString().slice(0, 10);
}

export function todayKey(): string {
  return utcDateKey(new Date().toISOString());
}

export function yesterdayKey(): string {
  return utcDateKey(new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString());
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

/** Group items by UTC date key; sort each bucket by score desc, then newest first, id desc. */
export function groupPublicationsByUtcDay(publications: Publication[]): DayGroup[] {
  const map = new Map<string, Publication[]>();
  for (const pub of publications) {
    const key = utcDateKey(pub.created_at);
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
