"use client";

import { useQueries, useQuery, type UseQueryOptions } from "@tanstack/react-query";
import { api } from "./api";
import { useAuth } from "./auth";
import { tr } from "./i18n";
import type { Enrollment, Paged, VersionSummary } from "./types";

type Query = Record<string, string | number | boolean | null | undefined>;

/** GET `path` with the caller's session. The user's ID is in the key so one account never sees another's cache. */
export function useApi<T>(
  path: string | null,
  query?: Query,
  options?: Omit<UseQueryOptions<T>, "queryKey" | "queryFn">,
) {
  const { user, ready } = useAuth();
  return useQuery<T>({
    queryKey: [path, query ?? null, user?.id ?? null],
    queryFn: () => api<T>(path as string, { query }),
    ...options,
    enabled: ready && path !== null && (options?.enabled ?? true),
  });
}

export const useMyEnrollments = (enabled = true) =>
  useApi<Paged<Enrollment>>("/me/enrollments", { page_size: 100 }, { enabled });

export const useVersion = (id: string | null) => useApi<VersionSummary>(id ? `/versions/${id}` : null);

/** Titles for a set of versions, for lists that only carry version IDs (grades, payments). */
export function useVersionTitles(ids: string[]): Record<string, string> {
  const { user, ready } = useAuth();
  const unique = Array.from(new Set(ids));
  const results = useQueries({
    queries: unique.map((id) => ({
      queryKey: [`/versions/${id}`, null, user?.id ?? null],
      queryFn: () => api<VersionSummary>(`/versions/${id}`),
      enabled: ready,
    })),
  });
  return Object.fromEntries(unique.map((id, i) => [id, results[i]?.data?.title ?? tr("Kozi", "Course")]));
}
