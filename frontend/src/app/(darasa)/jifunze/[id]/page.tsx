"use client";

import { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ClipboardCheck,
  ExternalLink,
  FileText,
  Flag,
  Lock,
  Menu,
  PlayCircle,
  Sparkles,
} from "@/components/icons";
import { ApiError, api } from "@/lib/api";
import { useApi, useMyEnrollments, useVersion } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText, percent } from "@/lib/sw";
import type { Enrollment, LearnerAssessment, Resource, Tool, Unit } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AssessmentView } from "@/components/darasa/assessment-view";
import { ResourceView } from "@/components/darasa/resource-view";
import { Photo } from "@/components/photo";
import { LogoMark } from "@/components/logo";
import { Protected } from "@/components/protected";
import { ErrorState, usePageTitle } from "@/components/states";
import { TutorChat } from "@/components/tutor-chat";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";

type Step =
  | { kind: "resource"; id: string; title: string; resource: Resource }
  | { kind: "assessment"; id: string; title: string; assessment: LearnerAssessment }
  | { kind: "finish"; id: "finish"; title: string };

function UnitPath({
  units,
  current,
  steps,
  stepId,
  onUnit,
  onStep,
}: {
  units: Unit[];
  current: string | null;
  steps: Step[];
  stepId: string | null;
  onUnit: (u: Unit) => void;
  onStep: (id: string) => void;
}) {
  return (
    <ol className="px-3 py-4">
      {units.map((u, i) => {
        const open = u.id === current;
        return (
          <li key={u.id} className="relative pb-1">
            {i < units.length - 1 && (
              <span
                className={cn("absolute top-10 left-[1.4375rem] h-[calc(100%-2.25rem)] w-0.5", u.completed ? "bg-success" : "bg-border")}
              />
            )}
            <button
              onClick={() => onUnit(u)}
              aria-current={open ? "step" : undefined}
              aria-disabled={u.locked}
              className={cn(
                "flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left",
                open ? "bg-anga" : "hover:bg-muted",
                u.locked && "cursor-not-allowed opacity-60",
              )}
            >
              <span
                className={cn(
                  "relative z-10 grid size-8 shrink-0 place-items-center rounded-full border-2 bg-white font-heading text-sm font-bold",
                  u.completed
                    ? "border-success bg-success text-white"
                    : open
                      ? "border-primary text-primary"
                      : "border-input text-muted-foreground",
                )}
              >
                {u.completed ? <Check className="size-4" strokeWidth={3} /> : u.locked ? <Lock className="size-3.5" /> : i + 1}
              </span>
              <span className="min-w-0 flex-1">
                <span className={cn("block text-sm leading-snug font-semibold", open && "text-usiku")}>{u.title}</span>
                <span className="block text-xs text-muted-foreground">
                  {u.completed
                    ? tr("Imekamilika", "Completed")
                    : u.locked
                      ? tr("Imefungwa", "Locked")
                      : u.required
                        ? tr("Ya lazima", "Required")
                        : tr("Si ya lazima", "Optional")}
                </span>
              </span>
            </button>
            {open && steps.length > 0 && (
              <ul className="mt-1 mb-2 ml-[2.875rem] space-y-0.5">
                {steps.map((s) => (
                  <li key={s.id}>
                    <button
                      onClick={() => onStep(s.id)}
                      aria-current={s.id === stepId ? "page" : undefined}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm",
                        s.id === stepId ? "bg-usiku text-white" : "text-muted-foreground hover:bg-muted hover:text-foreground",
                      )}
                    >
                      {s.kind === "resource" ? (
                        s.resource.type === "text" || s.resource.type === "pdf" ? (
                          <FileText className="size-3.5 shrink-0" />
                        ) : (
                          <PlayCircle className="size-3.5 shrink-0" />
                        )
                      ) : s.kind === "assessment" ? (
                        <ClipboardCheck className="size-3.5 shrink-0" />
                      ) : (
                        <Flag className="size-3.5 shrink-0" />
                      )}
                      <span className="flex-1">{s.title}</span>
                      {s.kind === "assessment" && s.assessment.requirement_met && s.assessment.attempts_used > 0 && (
                        <>
                          <Check className="size-3.5 shrink-0" />
                          <span className="sr-only">{tr("Imekamilika", "Completed")}</span>
                        </>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function Finish({
  unit,
  assessments,
  enrollment,
  isLast,
  onCompleted,
  onStep,
}: {
  unit: Unit;
  assessments: LearnerAssessment[];
  enrollment: Enrollment | undefined;
  isLast: boolean;
  onCompleted: () => void;
  onStep: (id: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [blocking, setBlocking] = useState<string[]>([]);
  const unmet = assessments.filter((a) => a.required && !a.requirement_met);
  const blockers = blocking.length ? assessments.filter((a) => blocking.includes(a.id)) : unmet;

  if (enrollment?.status === "completed" && unit.completed && isLast) {
    return (
      <div className="mx-auto max-w-xl text-center">
        <div className="mx-auto aspect-[5/3] max-w-sm overflow-hidden rounded-3xl">
          <Photo src="/images/complete.jpg" alt="" />
        </div>
        <h1 className="mt-8 text-4xl font-extrabold text-usiku">{tr("Hongera, umemaliza kozi", "Congratulations, you have finished the course")}</h1>
        <p className="mt-3 text-muted-foreground">
          {enrollment.grade_percent !== null && enrollment.grade_percent !== undefined
            ? tr(`Alama yako ya kozi ni ${percent(enrollment.grade_percent)}. `, `Your course grade is ${percent(enrollment.grade_percent)}. `)
            : ""}
          {tr("Kozi hii inabaki yako. Rudi wakati wowote kujikumbusha.", "This course stays yours. Come back any time to refresh your memory.")}
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Button size="lg" className="h-11 px-5" asChild>
            <Link href="/kozi">{tr("Tafuta kozi inayofuata", "Find your next course")}</Link>
          </Button>
          <Button size="lg" variant="outline" className="h-11 px-5" asChild>
            <Link href="/alama">{tr("Tazama alama zako", "View your grades")}</Link>
          </Button>
        </div>
      </div>
    );
  }

  async function complete() {
    setBusy(true);
    setBlocking([]);
    try {
      await api<Enrollment>(`/units/${unit.id}/complete`, { method: "POST" });
      toast.success(tr("Sehemu imekamilika.", "Unit completed."));
      onCompleted();
    } catch (e) {
      if (e instanceof ApiError && e.code === "ASSESSMENTS_INCOMPLETE") {
        setBlocking((e.fieldErrors.assessment_ids ?? "").split(",").map((s) => s.trim()).filter(Boolean));
      } else toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="text-3xl font-extrabold text-usiku sm:text-4xl">
        {unit.completed ? tr("Umekamilisha sehemu hii", "You have completed this unit") : tr("Kamilisha sehemu hii", "Complete this unit")}
      </h1>
      <p className="mt-2 text-muted-foreground">{unit.title}</p>
      {unit.completed ? (
        <p className="mt-6 flex items-center gap-2 font-semibold text-success">
          <Check className="size-5" /> {tr("Imekamilika. Sehemu inayofuata imefunguka.", "Completed. The next unit is now open.")}
        </p>
      ) : (
        <>
          {blockers.length > 0 && (
            <div className="mt-6 rounded-2xl border-2 border-warning/40 bg-warning/5 p-5">
              <p className="font-semibold">{tr("Maliza kazi hizi za lazima kwanza", "Finish these required tasks first")}</p>
              <ul className="mt-2 space-y-1">
                {blockers.map((a) => (
                  <li key={a.id}>
                    <button className="text-left font-medium text-primary hover:underline" onClick={() => onStep(a.id)}>
                      {a.title}
                    </button>
                    {a.pass_mark !== null && (
                      <span className="text-sm text-muted-foreground">
                        {" "}
                        {tr(`(alama ya kufaulu ${percent(a.pass_mark)})`, `(pass mark ${percent(a.pass_mark)})`)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Button className="mt-6 h-12 rounded-xl px-6 text-base" onClick={complete} loading={busy} disabled={busy || unmet.length > 0}>
            <Check /> {busy ? tr("Subiri...", "Please wait...") : tr("Kamilisha sehemu", "Complete unit")}
          </Button>
          <p className="mt-3 text-sm text-muted-foreground">
            {isLast
              ? tr("Hii ndiyo sehemu ya mwisho ya kozi.", "This is the last unit of the course.")
              : tr("Ukikamilisha, sehemu inayofuata itafunguka.", "Once you complete it, the next unit will open.")}
          </p>
        </>
      )}
    </div>
  );
}

function Classroom() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const version = useVersion(id);
  usePageTitle(version.data?.title);
  const units = useApi<Unit[]>(`/versions/${id}/units`);
  const enrollments = useMyEnrollments();
  const enrollment = enrollments.data?.items.find((e) => e.version_id === id);

  const list = useMemo(() => (units.data ?? []).slice().sort((a, b) => a.position - b.position), [units.data]);
  const wanted = params.get("sehemu");
  // Open the unit from the link, otherwise the first one still to do.
  const unit =
    list.find((u) => u.id === wanted && !u.locked) ??
    list.find((u) => !u.completed && !u.locked) ??
    // Everything done: open the last unit, where the completion screen is.
    (list.length > 0 && list.every((u) => u.completed) ? list[list.length - 1] : list[0]) ??
    null;

  const resources = useApi<Resource[]>(unit && !unit.locked ? `/units/${unit.id}/resources` : null);
  const assessments = useApi<LearnerAssessment[]>(unit && !unit.locked ? `/units/${unit.id}/assessments` : null);
  const tools = useApi<Tool[]>(unit && !unit.locked ? `/units/${unit.id}/tools` : null);

  const steps = useMemo<Step[]>(() => {
    if (!resources.data || !assessments.data) return [];
    return [
      ...resources.data.map((r): Step => ({ kind: "resource", id: r.id, title: r.title, resource: r })),
      ...assessments.data.map((a): Step => ({ kind: "assessment", id: a.id, title: a.title, assessment: a })),
      { kind: "finish", id: "finish", title: tr("Kamilisha sehemu", "Complete unit") },
    ];
  }, [resources.data, assessments.data]);

  // The open step belongs to one unit; moving to another unit starts at its first step.
  const [picked, setPicked] = useState<{ unitId: string; stepId: string } | null>(null);
  const [menu, setMenu] = useState(false);
  const stepId = picked && picked.unitId === unit?.id ? picked.stepId : null;
  const index = Math.max(0, steps.findIndex((s) => s.id === stepId));
  const step = steps[index];

  function openUnit(u: Unit) {
    if (u.locked) {
      toast.info(tr("Sehemu hii itafunguka ukikamilisha zilizotangulia.", "This unit will open once you complete the ones before it."));
      return;
    }
    router.replace(`/jifunze/${id}?sehemu=${u.id}`, { scroll: false });
    setMenu(false);
  }
  function openStep(sid: string) {
    if (unit) setPicked({ unitId: unit.id, stepId: sid });
    setMenu(false);
    window.scrollTo({ top: 0 });
  }
  async function afterComplete() {
    await queryClient.invalidateQueries();
    const next = list[list.findIndex((u) => u.id === unit?.id) + 1];
    // With no next unit, pin this one in the URL: otherwise the "first unit still to do" fallback
    // would jump back to unit 1 and hide the course-completed screen.
    router.replace(`/jifunze/${id}?sehemu=${(next ?? unit)?.id}`, { scroll: false });
  }

  if (units.isError) {
    const notOwned = units.error instanceof ApiError && (units.error.status === 403 || units.error.status === 404);
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        {notOwned ? (
          <>
            <h1 className="text-3xl font-extrabold text-usiku">{tr("Bado hujajiunga na kozi hii", "You have not joined this course yet")}</h1>
            <p className="mt-2 text-muted-foreground">{tr("Jiunge kwanza ili ufungue masomo yake.", "Join first to open its lessons.")}</p>
            <Button className="mt-6 h-11 px-5" asChild>
              <Link href={`/kozi/${id}`}>{tr("Tazama kozi", "View course")}</Link>
            </Button>
          </>
        ) : (
          <ErrorState error={units.error} retry={() => units.refetch()} />
        )}
      </div>
    );
  }

  const path = (
    <UnitPath units={list} current={unit?.id ?? null} steps={steps} stepId={step?.id ?? null} onUnit={openUnit} onStep={openStep} />
  );
  const progress = enrollment?.progress_percent ?? 0;
  const loadingUnit = units.isPending || (unit && !unit.locked && (resources.isPending || assessments.isPending));

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#maudhui"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-usiku focus:px-4 focus:py-2 focus:text-white"
      >
        {tr("Ruka hadi maudhui", "Skip to content")}
      </a>
      <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b bg-white px-3 sm:px-5">
        <Sheet open={menu} onOpenChange={setMenu}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon-lg" className="lg:hidden" aria-label={tr("Fungua orodha ya sehemu", "Open the list of units")}>
              <Menu className="size-5" />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-80 overflow-y-auto p-0">
            <SheetHeader className="border-b">
              <SheetTitle className="font-heading text-usiku">{tr("Sehemu za kozi", "Course units")}</SheetTitle>
              <SheetDescription className="sr-only">{tr("Chagua sehemu au somo", "Choose a unit or lesson")}</SheetDescription>
            </SheetHeader>
            <Link href="/jifunze" className="flex items-center gap-2 border-b px-5 py-3 text-sm font-semibold text-primary">
              <ArrowLeft className="size-4" /> {tr("Rudi kwenye kozi zangu", "Back to my courses")}
            </Link>
            {path}
          </SheetContent>
        </Sheet>
        <Link href="/jifunze" aria-label={tr("Rudi kwenye kozi zangu", "Back to my courses")} className="hidden items-center gap-2 lg:flex">
          <LogoMark />
        </Link>
        <div className="min-w-0 flex-1">
          <p className="truncate font-heading font-bold text-usiku">{version.data?.title ?? " "}</p>
          <div className="flex items-center gap-3">
            <Progress value={progress} className="h-1.5 max-w-56" aria-label={tr("Maendeleo ya kozi", "Course progress")} />
            <span className="shrink-0 text-xs font-medium text-muted-foreground">{tr(`${Math.round(progress)}% umemaliza`, `${Math.round(progress)}% complete`)}</span>
          </div>
        </div>
        <Sheet>
          <SheetTrigger asChild>
            <Button variant="outline" className="h-10 gap-2 border-primary/40 px-3.5 text-primary" aria-label={tr("Uliza msaidizi", "Ask the AI tutor")}>
              <Sparkles className="size-4" /> <span className="hidden sm:inline">{tr("Uliza msaidizi", "Ask the AI tutor")}</span>
            </Button>
          </SheetTrigger>
          <SheetContent side="right" className="flex w-full flex-col gap-0 p-0 sm:max-w-md">
            <SheetHeader className="border-b">
              <SheetTitle className="font-heading text-usiku">{tr("Msaidizi wa kozi hii", "AI tutor for this course")}</SheetTitle>
              <SheetDescription>
                {tr("Anajibu kutoka kwenye masomo ya kozi hii uliyoyafungua.", "It answers from the lessons of this course that you have unlocked.")}
              </SheetDescription>
            </SheetHeader>
            <TutorChat versionId={id} />
          </SheetContent>
        </Sheet>
        <Button variant="ghost" className="hidden h-10 sm:flex" asChild>
          <Link href="/jifunze">{tr("Toka darasani", "Leave classroom")}</Link>
        </Button>
      </header>

      <div className="flex flex-1">
        <aside className="sticky top-16 hidden h-[calc(100vh-4rem)] w-80 shrink-0 overflow-y-auto border-r bg-sidebar lg:block">
          {units.isPending ? (
            <div className="space-y-3 p-4">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : (
            path
          )}
        </aside>

        <main id="maudhui" className="min-w-0 flex-1">
          <div className="mx-auto max-w-3xl px-4 py-10 sm:px-8">
            {loadingUnit ? (
              <div className="space-y-4" aria-busy="true">
                <Skeleton className="h-10 w-2/3" />
                <Skeleton className="h-64 w-full" />
              </div>
            ) : !unit ? (
              <p className="text-muted-foreground">{tr("Kozi hii haina sehemu bado.", "This course has no units yet.")}</p>
            ) : resources.isError || assessments.isError ? (
              <ErrorState error={resources.error ?? assessments.error} retry={() => queryClient.invalidateQueries()} />
            ) : step ? (
              <>
                {step.kind === "resource" && <ResourceView key={step.id} resource={step.resource} />}
                {step.kind === "assessment" && <AssessmentView key={step.id} assessment={step.assessment} />}
                {step.kind === "finish" && (
                  <Finish
                    unit={unit}
                    assessments={assessments.data ?? []}
                    enrollment={enrollment}
                    isLast={list[list.length - 1]?.id === unit.id}
                    onCompleted={afterComplete}
                    onStep={openStep}
                  />
                )}

                {step.kind !== "finish" && index === 0 && (tools.data?.length ?? 0) > 0 && (
                  <div className="mt-10 rounded-2xl border p-5">
                    <p className="font-semibold">{tr("Zana utakazotumia kwenye sehemu hii", "Tools you will use in this unit")}</p>
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {tools.data?.map((t) => (
                        <li key={t.id}>
                          <a
                            href={t.url}
                            target="_blank"
                            rel="noreferrer"
                            className="flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm hover:border-primary hover:text-primary"
                          >
                            {t.name} <ExternalLink className="size-3.5" />
                          </a>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <nav aria-label={tr("Hatua za sehemu", "Unit steps")} className="mt-12 flex items-center justify-between gap-3 border-t pt-6">
                  <Button
                    variant="outline"
                    className="h-11 px-4"
                    disabled={index === 0}
                    onClick={() => openStep(steps[index - 1].id)}
                  >
                    <ArrowLeft /> {tr("Iliyotangulia", "Previous")}
                  </Button>
                  <span className="text-sm text-muted-foreground">
                    {tr(`${index + 1} kati ya ${steps.length}`, `${index + 1} of ${steps.length}`)}
                  </span>
                  {index < steps.length - 1 ? (
                    <Button className="h-11 px-4" onClick={() => openStep(steps[index + 1].id)}>
                      {tr("Inayofuata", "Next")} <ArrowRight />
                    </Button>
                  ) : (
                    <span className="w-28" />
                  )}
                </nav>
              </>
            ) : null}
          </div>
        </main>
      </div>
    </div>
  );
}

export default function ClassroomPage() {
  return (
    <Protected roles={["learner"]}>
      <Suspense>
        <Classroom />
      </Suspense>
    </Protected>
  );
}
