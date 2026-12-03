"use client";

import Link from "next/link";
import { useApi, useVersionTitles } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { percent } from "@/lib/sw";
import type { GradeEntry, Paged } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";

function Ring({ value }: { value: number | null }) {
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative size-24 shrink-0" role="img" aria-label={tr(`Alama ya kozi: ${percent(value)}`, `Course grade: ${percent(value)}`)}>
      <svg viewBox="0 0 80 80" className="size-full -rotate-90">
        <circle cx="40" cy="40" r={r} fill="none" stroke="var(--border)" strokeWidth="8" />
        {value !== null && (
          <circle
            cx="40"
            cy="40"
            r={r}
            fill="none"
            stroke="var(--primary)"
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={`${(value / 100) * c} ${c}`}
          />
        )}
      </svg>
      <span className="absolute inset-0 grid place-items-center font-heading text-lg font-extrabold text-usiku">
        {value === null ? "?" : `${Math.round(value)}%`}
      </span>
    </div>
  );
}

function Grades() {
  const grades = useApi<Paged<GradeEntry>>("/me/grades", { page_size: 100 });
  const titles = useVersionTitles(grades.data?.items.map((g) => g.version_id) ?? []);

  return (
    <Page>
      <PageHeader
        title={tr("Alama", "Grades")}
        lead={tr(
          "Alama ya kozi ni wastani wa alama zako bora kwenye kazi zinazopewa alama. Kurudia jaribio hakushushi alama.",
          "Your course grade is the average of your best scores on graded work. Retaking a quiz never lowers your grade.",
        )}
      />
      {grades.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : grades.isError ? (
        <ErrorState error={grades.error} retry={() => grades.refetch()} />
      ) : grades.data.items.length === 0 ? (
        <Empty
          title={tr("Hakuna alama bado", "No grades yet")}
          hint={tr(
            "Alama zitaonekana hapa ukishafanya jaribio la kwanza.",
            "Your grades will appear here once you take your first quiz.",
          )}
        >
          <Link href="/jifunze" className="font-semibold text-primary hover:underline">
            {tr("Nenda kwenye kozi zako", "Go to your courses")}
          </Link>
        </Empty>
      ) : (
        <div className="space-y-6">
          {grades.data.items.map((g) => (
            <section key={g.enrollment_id} className="rounded-2xl border p-5 sm:p-6">
              <div className="flex items-center gap-5">
                <Ring value={g.grade_percent} />
                <div>
                  <h2 className="text-xl font-bold text-usiku">
                    <Link href={`/jifunze/${g.version_id}`} className="hover:text-primary">
                      {titles[g.version_id]}
                    </Link>
                  </h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {g.grade_percent === null
                      ? tr("Hakuna kazi iliyopewa alama bado.", "Nothing has been graded yet.")
                      : tr(
                          `Kazi ${g.assessments.length} zimepewa alama.`,
                          g.assessments.length === 1 ? "1 item graded." : `${g.assessments.length} items graded.`,
                        )}
                    {g.pending_count > 0 &&
                      tr(
                        ` ${g.pending_count} zinasubiri mapitio ya mkufunzi.`,
                        ` ${g.pending_count} awaiting tutor review.`,
                      )}
                  </p>
                </div>
              </div>
              {g.assessments.length > 0 && (
                <ul className="mt-5 divide-y border-t">
                  {g.assessments.map((a) => (
                    <li key={a.assessment_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                      <span className="min-w-48 flex-1 font-medium">{a.title}</span>
                      <span className="h-2 w-32 overflow-hidden rounded-full bg-muted" aria-hidden>
                        <span className="block h-full rounded-full bg-primary" style={{ width: `${a.score_percent ?? 0}%` }} />
                      </span>
                      <span className="min-w-14 text-right font-heading whitespace-nowrap font-bold text-usiku">{percent(a.score_percent)}</span>
                      <span
                        className={cn(
                          "w-24 text-right text-sm font-medium",
                          a.passed === true ? "text-success" : a.passed === false ? "text-warning" : "text-muted-foreground",
                        )}
                      >
                        {a.passed === true
                          ? tr("Umefaulu", "Passed")
                          : a.passed === false
                            ? tr("Hujafaulu", "Not passed")
                            : a.pending
                              ? tr("Inasubiri", "Pending")
                              : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      )}
    </Page>
  );
}

export default function GradesPage() {
  return (
    <Protected roles={["learner"]}>
      <Grades />
    </Protected>
  );
}
