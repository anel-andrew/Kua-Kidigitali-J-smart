"use client";

import { useState } from "react";
import Link from "next/link";
import { CalendarClock } from "@/components/icons";
import { useApi, useVersionTitles } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { ASSESSMENT, date } from "@/lib/sw";
import type { MyAssessment, Paged } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AssessmentStatusBadge, assessmentStatus } from "@/components/assessment-status";
import { Segmented } from "@/components/segmented";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";

function Assessments() {
  const all = useApi<Paged<MyAssessment>>("/me/assessments", { page_size: 100 });
  const items = all.data?.items ?? [];
  const titles = useVersionTitles(items.map((m) => m.version_id));
  const [filter, setFilter] = useState<"todo" | "all" | "done">("todo");
  const filters = [
    { value: "todo" as const, label: tr("Za kufanya", "To do") },
    { value: "done" as const, label: tr("Zilizofanywa", "Done") },
    { value: "all" as const, label: tr("Zote", "All") },
  ];
  const isTodo = (m: MyAssessment) => ["danger", "warning"].includes(assessmentStatus(m).tone);
  const isDone = (m: MyAssessment) => ["success", "info"].includes(assessmentStatus(m).tone);
  const shown = items.filter((m) => (filter === "todo" ? isTodo(m) : filter === "done" ? isDone(m) : true));
  const byCourse = new Map<string, MyAssessment[]>();
  for (const m of shown) byCourse.set(m.version_id, [...(byCourse.get(m.version_id) ?? []), m]);

  return (
    <Page>
      <PageHeader
        title={tr("Tathmini zangu", "My assessments")}
        lead={tr(
          "Majaribio, kazi za vitendo na mazoezi ya kozi zako zote, na hali ya kila moja.",
          "Quizzes, practical work and exercises across all your courses, with the status of each.",
        )}
      />
      <Segmented
        className="mb-6"
        label={tr("Chuja", "Filter")}
        value={filter}
        onChange={setFilter}
        options={filters.map((f) => ({
          value: f.value,
          label: f.value === "todo" && items.filter(isTodo).length > 0 ? `${f.label} (${items.filter(isTodo).length})` : f.label,
        }))}
      />
      {all.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : all.isError ? (
        <ErrorState error={all.error} retry={() => all.refetch()} />
      ) : shown.length === 0 ? (
        <Empty
          title={
            filter === "todo"
              ? tr("Huna kazi inayokusubiri", "Nothing is waiting for you")
              : tr("Hakuna tathmini hapa bado", "No assessments here yet")
          }
          hint={
            items.length === 0
              ? tr("Tathmini zitaonekana hapa ukishajiunga na kozi.", "Assessments appear here once you join a course.")
              : undefined
          }
        />
      ) : (
        <div className="space-y-8">
          {[...byCourse.entries()].map(([versionId, list]) => (
            <section key={versionId}>
              <h2 className="text-xl font-bold text-usiku">
                <Link href={`/jifunze/${versionId}`} className="hover:text-primary">
                  {titles[versionId]}
                </Link>
              </h2>
              <ul className="mt-3 divide-y rounded-2xl border bg-white">
                {list.map((m) => {
                  const a = m.assessment;
                  const row = (
                    <>
                      <span className="min-w-0 flex-1">
                        <span className="block font-semibold">{a.title}</span>
                        <span className="block text-sm text-muted-foreground">
                          {ASSESSMENT[a.type]}
                          {a.max_attempts !== null &&
                            tr(
                              `, majaribio ${a.attempts_used} kati ya ${a.max_attempts}`,
                              `, ${a.attempts_used} of ${a.max_attempts} attempts used`,
                            )}
                        </span>
                      </span>
                      {a.deadline && (
                        <span className="flex items-center gap-1.5 text-sm text-muted-foreground">
                          <CalendarClock className="size-4" /> {tr("Mwisho", "Due")} {date(a.deadline, true)}
                        </span>
                      )}
                      <AssessmentStatusBadge item={m} />
                    </>
                  );
                  const cls = "flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5";
                  return (
                    <li key={a.id}>
                      {m.locked ? (
                        <div className={cn(cls, "opacity-70")}>{row}</div>
                      ) : (
                        <Link href={`/jifunze/${m.version_id}?sehemu=${a.unit_id}`} className={cn(cls, "hover:bg-muted")}>
                          {row}
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </Page>
  );
}

export default function AssessmentsPage() {
  return (
    <Protected roles={["learner"]}>
      <Assessments />
    </Protected>
  );
}
