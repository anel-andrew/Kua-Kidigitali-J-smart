"use client";

import { useState } from "react";
import { useQueries } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useMyEnrollments } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { usePageTitle } from "@/components/states";
import type { VersionSummary } from "@/lib/types";
import { Protected } from "@/components/protected";
import { TutorChat } from "@/components/tutor-chat";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

function Tutor() {
  usePageTitle("Kua AI Mentor");
  const { user } = useAuth();
  const enrollments = useMyEnrollments();
  const ids = enrollments.data?.items.map((e) => e.version_id) ?? [];
  const versions = useQueries({
    queries: ids.map((id) => ({
      queryKey: [`/versions/${id}`, null, user?.id ?? null],
      queryFn: () => api<VersionSummary>(`/versions/${id}`),
    })),
  });
  const [scope, setScope] = useState("all");

  return (
    <div className="mx-auto flex h-[calc(100dvh-4rem)] w-full max-w-3xl flex-col px-0 sm:px-6 sm:py-6">
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-white sm:rounded-3xl sm:border">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
          <h1 className="text-xl font-extrabold text-usiku">Kua AI Mentor</h1>
          <Select value={scope} onValueChange={setScope}>
            <SelectTrigger className="h-10 w-64 max-w-full" aria-label={tr("Chagua kozi ya kuuliza", "Choose a course to ask about")}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{tr("Kozi zangu zote", "All my courses")}</SelectItem>
              {ids.map((id, i) => (
                <SelectItem key={id} value={id}>
                  {versions[i]?.data?.title ?? tr("Kozi", "Course")}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {/* A new scope starts a new conversation, so an answer never mixes two scopes. */}
        <TutorChat key={scope} versionId={scope === "all" ? undefined : scope} />
      </div>
    </div>
  );
}

export default function TutorPage() {
  return (
    <Protected roles={["learner"]}>
      <Tutor />
    </Protected>
  );
}
