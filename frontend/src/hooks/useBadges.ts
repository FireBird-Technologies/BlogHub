import { useQuery } from "@tanstack/react-query";
import api from "../lib/api";
import type { Badge } from "../types/models";

// Badges are awarded at most once an hour (day badges just after UTC midnight, month
// badges on the 1st), so an hour of staleness is plenty — and overrides the global
// `staleTime: Infinity`, which would otherwise pin a tab to yesterday's winner.
const BADGE_STALE_MS = 60 * 60 * 1000;

export function useBadge(id: string | undefined) {
  return useQuery<Badge, Error>({
    queryKey: ["badge", id],
    queryFn: () => api.get<Badge>(`/api/badges/${id}`).then((r) => r.data),
    enabled: Boolean(id),
    retry: false,
  });
}

export function usePublicationBadges(publicationId: string | undefined) {
  return useQuery<Badge[], Error>({
    queryKey: ["badges", "publication", publicationId],
    queryFn: () =>
      api.get<Badge[]>(`/api/publications/${publicationId}/badges`).then((r) => r.data),
    enabled: Boolean(publicationId),
    staleTime: BADGE_STALE_MS,
  });
}

export function useMyBadges(enabled = true) {
  return useQuery<Badge[], Error>({
    queryKey: ["badges", "mine"],
    queryFn: () => api.get<Badge[]>("/api/users/me/badges").then((r) => r.data),
    enabled,
    staleTime: BADGE_STALE_MS,
  });
}
