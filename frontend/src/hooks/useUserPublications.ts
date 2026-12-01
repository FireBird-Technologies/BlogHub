import { useInfiniteQuery } from "@tanstack/react-query";
import api from "../lib/api";
import type { PaginatedPublications } from "../types/models";
import { FEED_TIMEZONE } from "./usePublications";

export function useUserPublications(userId: string | undefined) {
  return useInfiniteQuery<PaginatedPublications, Error>({
    queryKey: ["user-publications", userId, FEED_TIMEZONE],
    queryFn: ({ pageParam }) =>
      api
        .get<PaginatedPublications>(`/api/users/${userId}/publications`, {
          params: { cursor: pageParam, limit: 20, tz: FEED_TIMEZONE },
        })
        .then((r) => r.data),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    enabled: !!userId,
  });
}
