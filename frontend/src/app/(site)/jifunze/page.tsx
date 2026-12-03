"use client";

import Link from "next/link";
import { useQueries } from "@tanstack/react-query";
import { ArrowRight, CalendarClock, ClipboardCheck } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi, useMyEnrollments } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { ASSESSMENT, date } from "@/lib/sw";
import type { MyAssessment, Paged, VersionSummary } from "@/lib/types";
import { CourseCard, CourseCover, CourseGridSkeleton } from "@/components/course-card";
import { AssessmentStatusBadge } from "@/components/assessment-status";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, Page, usePageTitle } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";

function Dashboard() {
  usePageTitle(tr("Ninajifunza", "My learning"));
  const { user } = useAuth();
  const enrollments = useMyEnrollments();
  const items = enrollments.data?.items ?? [];
  const versions = useQueries({
    queries: items.map((e) => ({
      queryKey: [`/versions/${e.version_id}`, null, user?.id ?? null],
      queryFn: () => api<VersionSummary>(`/versions/${e.version_id}`),
    })),
  });
  const todo = useApi<Paged<MyAssessment>>("/me/assessments", { page_size: 50 });
  const recommended = useApi<Paged<VersionSummary>>("/recommendations", { page_size: 3 });

  const courses = items
    .map((e, i) => ({ enrollment: e, version: versions[i]?.data }))
    .filter((c): c is { enrollment: (typeof items)[number]; version: VersionSummary } => !!c.version);
  const current =
    courses
      .filter((c) => c.enrollment.status === "active")
      .sort((a, b) => b.enrollment.progress_percent - a.enrollment.progress_percent || b.enrollment.enrolled_at.localeCompare(a.enrollment.enrolled_at))[0] ?? null;
  const pending = (todo.data?.items ?? []).filter(
    (m) => !m.locked && m.assessment.can_submit && !m.assessment.requirement_met && m.assessment.type !== "exercise",
  );
  const loading = enrollments.isPending || versions.some((v) => v.isPending);

  return (
    <Page>
      <h1 className="text-3xl font-extrabold text-usiku sm:text-4xl">
        {tr(`Habari, ${user?.name.split(" ")[0] ?? ""}`, `Hello, ${user?.name.split(" ")[0] ?? ""}`)}
      </h1>

      {enrollments.isError ? (
        <div className="mt-8">
          <ErrorState error={enrollments.error} retry={() => enrollments.refetch()} />
        </div>
      ) : loading ? (
        <div className="mt-8">
          <CourseGridSkeleton />
        </div>
      ) : courses.length === 0 ? (
        <div className="mt-8">
          <Empty
            title={tr("Bado hujajiunga na kozi yoyote", "You have not joined any course yet")}
            hint={tr(
              "Anza na kozi ya bure. Unaweza kumaliza somo la kwanza leo.",
              "Start with a free course. You can finish the first lesson today.",
            )}
          >
            <Button size="lg" className="h-11 px-5" asChild>
              <Link href="/kozi">{tr("Chagua kozi", "Choose a course")}</Link>
            </Button>
          </Empty>
        </div>
      ) : (
        <>
          {current && (
            <Link
              href={`/jifunze/${current.version.id}`}
              className="group mt-8 grid overflow-hidden rounded-3xl bg-usiku text-white sm:grid-cols-[20rem_1fr]"
            >
              <CourseCover version={current.version} className="hidden sm:block" />
              <div className="flex flex-col justify-center gap-4 p-6 sm:p-8">
                <p className="text-sm text-white/70">{tr("Endelea ulipoishia", "Pick up where you left off")}</p>
                <h2 className="text-2xl leading-tight font-extrabold sm:text-3xl">{current.version.title}</h2>
                <div className="flex items-center gap-3">
                  <Progress
                    value={current.enrollment.progress_percent}
                    className="h-2 max-w-xs bg-white/20 [&>div]:bg-white"
                    aria-label={tr("Maendeleo", "Progress")}
                  />
                  <span className="text-sm font-semibold">{Math.round(current.enrollment.progress_percent)}%</span>
                </div>
                <span className="flex w-fit items-center gap-2 rounded-xl bg-white px-5 py-2.5 font-semibold text-usiku group-hover:bg-anga">
                  {tr("Endelea kujifunza", "Continue learning")} <ArrowRight className="size-4" />
                </span>
              </div>
            </Link>
          )}

          {pending.length > 0 && (
            <section className="mt-12">
              <div className="flex items-end justify-between gap-4">
                <h2 className="text-2xl font-extrabold text-usiku">{tr("Kazi zinazokusubiri", "Work waiting for you")}</h2>
                <Link href="/tathmini" className="text-sm font-semibold text-primary hover:underline">
                  {tr("Tazama tathmini zote", "See all assessments")}
                </Link>
              </div>
              <ul className="mt-4 divide-y rounded-2xl border">
                {pending.slice(0, 5).map((m) => (
                  <li key={m.assessment.id}>
                    <Link
                      href={`/jifunze/${m.version_id}?sehemu=${m.assessment.unit_id}`}
                      className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3.5 hover:bg-muted"
                    >
                      <ClipboardCheck className="size-5 text-primary" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-semibold">{m.assessment.title}</span>
                        <span className="block text-sm text-muted-foreground">
                          {ASSESSMENT[m.assessment.type]}
                          {m.assessment.required ? tr(", ya lazima", ", required") : ""}
                          {m.latest_submission?.status === "revision_requested"
                            ? tr(", mkufunzi ameomba marekebisho", ", tutor asked for changes")
                            : ""}
                        </span>
                      </span>
                      {m.assessment.deadline && (
                        <span className="flex items-center gap-1.5 text-sm text-warning">
                          <CalendarClock className="size-4" />{" "}
                          {tr(`Mwisho ${date(m.assessment.deadline)}`, `Due ${date(m.assessment.deadline)}`)}
                        </span>
                      )}
                      <AssessmentStatusBadge item={m} />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="mt-12">
            <h2 className="text-2xl font-extrabold text-usiku">{tr("Kozi zangu", "My courses")}</h2>
            <div className="mt-4 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {courses.map((c) => (
                <CourseCard
                  key={c.enrollment.id}
                  version={{ ...c.version, owned: true }}
                  progress={c.enrollment.progress_percent}
                />
              ))}
            </div>
          </section>
        </>
      )}

      {(recommended.data?.items.length ?? 0) > 0 && (
        <section className="mt-14">
          <h2 className="text-2xl font-extrabold text-usiku">{tr("Zinazokufaa kufuatia", "Recommended next")}</h2>
          <div className="mt-4 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {recommended.data?.items.map((v) => <CourseCard key={v.id} version={v} />)}
          </div>
        </section>
      )}
    </Page>
  );
}

export default function LearnPage() {
  return (
    <Protected roles={["learner"]}>
      <Dashboard />
    </Protected>
  );
}
