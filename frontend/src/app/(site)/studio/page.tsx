"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Plus } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText, fieldErrors, percent, price } from "@/lib/sw";
import type { Overview, Paged, Version, VersionSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CourseCover } from "@/components/course-card";
import { Empty, ErrorState, FieldError, Page, PageHeader } from "@/components/states";
import { StatusBadge, Stat, TrendBars } from "@/components/studio/stat";
import { clearOnInput, focusFirstInvalid, problems, atLeast, required } from "@/lib/validate";
import { Segmented } from "@/components/segmented";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

// Both languages are stored; the label is picked with tr() at render time.
const FILTERS: { value: string; label: [string, string] }[] = [
  { value: "", label: ["Zote", "All"] },
  { value: "draft", label: ["Rasimu", "Drafts"] },
  { value: "published", label: ["Zilizochapishwa", "Published"] },
  { value: "archived", label: ["Kumbukumbu", "Archived"] },
];

function NewCourse() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [structure, setStructure] = useState<"modular" | "standalone">("modular");
  const [paid, setPaid] = useState(false);
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function create(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      title: [required(title)],
      ...(paid ? { price_tzs: [required(amount), atLeast(amount, 500, "TSh ")] } : {}),
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    if (paid && Number(amount) < 500) {
      setErrors({ price_tzs: tr("Bei ya chini ni TSh 500.", "The minimum price is TSh 500.") });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      const version = await api<Version>("/courses", {
        method: "POST",
        body: { title: title.trim(), structure, access_type: paid ? "paid" : "free", price_tzs: paid ? Number(amount) : 0 },
      });
      router.push(`/studio/kozi/${version.id}`);
    } catch (err) {
      setErrors(fieldErrors(err));
      toast.error(errorText(err));
      setBusy(false);
    }
  }

  const choice = (on: boolean) =>
    cn("flex-1 rounded-xl border-2 px-4 py-3 text-left", on ? "border-primary bg-anga" : "border-border hover:border-input");

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="h-11 px-4">
          <Plus /> {tr("Kozi mpya", "New course")}
        </Button>
      </DialogTrigger>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{tr("Anzisha kozi mpya", "Create a new course")}</DialogTitle>
          <DialogDescription>
            {tr(
              "Inaanza kama rasimu. Wanafunzi hawataiona hadi uichapishe.",
              "It starts as a draft. Learners will not see it until you publish it.",
            )}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={create} onInput={clearOnInput(setErrors)} className="space-y-5" noValidate>
          <div>
            <Label htmlFor="c-title">{tr("Jina la kozi", "Course title")}</Label>
            <Input id="c-title" data-field="title" aria-invalid={!!errors.title} aria-describedby="c-title-error" className="mt-1.5 h-11" value={title} onChange={(e) => setTitle(e.target.value)}  autoFocus />
            <FieldError id="c-title-error" message={errors.title} />
          </div>
          <fieldset>
            <legend className="text-sm font-medium">{tr("Muundo", "Structure")}</legend>
            <div className="mt-1.5 flex gap-3">
              <button type="button" aria-pressed={structure === "modular"} className={choice(structure === "modular")} onClick={() => setStructure("modular")}>
                <span className="block font-semibold">{tr("Sehemu nyingi", "Several units")}</span>
                <span className="block text-sm text-muted-foreground">{tr("Zinafunguka moja baada ya nyingine", "They unlock one after another")}</span>
              </button>
              <button type="button" aria-pressed={structure === "standalone"} className={choice(structure === "standalone")} onClick={() => setStructure("standalone")}>
                <span className="block font-semibold">{tr("Sehemu moja", "One unit")}</span>
                <span className="block text-sm text-muted-foreground">{tr("Kozi fupi isiyogawanywa", "A short course that is not split up")}</span>
              </button>
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-sm font-medium">{tr("Bei", "Price")}</legend>
            <div className="mt-1.5 flex gap-3">
              <button type="button" aria-pressed={!paid} className={choice(!paid)} onClick={() => setPaid(false)}>
                <span className="block font-semibold">{tr("Bure", "Free")}</span>
              </button>
              <button type="button" aria-pressed={paid} className={choice(paid)} onClick={() => setPaid(true)}>
                <span className="block font-semibold">{tr("Ya kulipia", "Paid")}</span>
              </button>
            </div>
            {paid && (
              <div className="mt-3">
                <Label htmlFor="c-price">{tr("Bei kwa shilingi (TSh)", "Price in shillings (TSh)")}</Label>
                <Input id="c-price" data-field="price_tzs" aria-invalid={!!errors.price_tzs} aria-describedby="c-price-error" type="number" min={500} step={100} className="mt-1.5 h-11" value={amount} onChange={(e) => setAmount(e.target.value)}  />
                <FieldError id="c-price-error" message={errors.price_tzs} />
              </div>
            )}
          </fieldset>
          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              {busy ? tr("Inaanzisha...", "Creating...") : tr("Anzisha kozi", "Create course")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function StudioPage() {
  const { user } = useAuth();
  const admin = user?.role === "super_admin";
  const [status, setStatus] = useState("");
  const overview = useApi<Overview>("/analytics/overview");
  const courses = useApi<Paged<VersionSummary>>("/staff/courses", { status, page_size: 100 });
  const o = overview.data;

  return (
    <Page>
      <PageHeader
        title="Studio"
        lead={
          admin
            ? tr("Hali ya jukwaa zima na kozi zote.", "The state of the whole platform and every course.")
            : tr("Kozi ulizokabidhiwa na wanafunzi wake.", "The courses assigned to you and their learners.")
        }
      >
        <NewCourse />
      </PageHeader>

      {overview.isError ? (
        <ErrorState error={overview.error} retry={() => overview.refetch()} />
      ) : !o ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_1fr_1.4fr]">
          <div className="grid gap-4">
            <Stat
              label={tr("Wanafunzi", "Learners")}
              value={o.learners}
              note={tr(`${o.active_learners} wamejifunza ndani ya siku 30`, `${o.active_learners} active in the last 30 days`)}
            />
            <Stat
              label={tr("Waliomaliza kozi", "Course completions")}
              value={o.completions}
              note={tr(`Kiwango cha kumaliza: ${percent(o.completion_rate)}`, `Completion rate: ${percent(o.completion_rate)}`)}
            />
          </div>
          <div className="grid gap-4">
            <Stat
              label={tr("Wastani wa alama", "Average score")}
              value={percent(o.average_grade)}
              note={tr(
                `Kazi ${o.graded_count} zimepewa alama`,
                o.graded_count === 1 ? "1 submission graded" : `${o.graded_count} submissions graded`,
              )}
            />
            <Link href="/studio/mapitio" className="block">
              <Stat
                label={tr("Kazi zinazosubiri mapitio", "Work awaiting review")}
                value={o.pending_submissions}
                note={
                  o.pending_reviews
                    ? tr(
                        `${o.pending_reviews} una rasimu ya mapitio`,
                        o.pending_reviews === 1 ? "1 has a draft review" : `${o.pending_reviews} have a draft review`,
                      )
                    : tr("Bonyeza kuzipitia", "Click to review them")
                }
                className={cn("h-full hover:border-primary", o.pending_submissions > 0 && "border-primary bg-anga")}
              />
            </Link>
          </div>
          <div className="rounded-2xl border bg-white p-5">
            <div className="flex items-baseline justify-between">
              <p className="text-sm text-muted-foreground">{tr("Waliojiunga kwa siku, siku 30 zilizopita", "Enrolments per day, last 30 days")}</p>
              <p className="font-heading text-xl font-extrabold text-usiku">{tr(`${o.enrollments} jumla`, `${o.enrollments} total`)}</p>
            </div>
            <div className="mt-8">
              <TrendBars unit={tr("Waliojiunga", "Enrolments")} points={o.trend.map((t) => ({ date: t.date, value: t.enrollments }))} />
            </div>
          </div>
        </div>
      )}

      <section className="mt-12">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-2xl font-extrabold text-usiku">{tr("Kozi", "Courses")}</h2>
          <Segmented
            label={tr("Chuja kwa hali", "Filter by status")}
            value={status}
            onChange={setStatus}
            options={FILTERS.map((f) => ({ value: f.value, label: tr(f.label[0], f.label[1]) }))}
          />
        </div>
        <div className="mt-4">
          {courses.isPending ? (
            <Skeleton className="h-40 w-full" />
          ) : courses.isError ? (
            <ErrorState error={courses.error} retry={() => courses.refetch()} />
          ) : courses.data.items.length === 0 ? (
            <Empty
              title={status ? tr("Hakuna kozi katika hali hii", "No courses with this status") : tr("Bado huna kozi", "You have no courses yet")}
              hint={
                status
                  ? undefined
                  : tr(
                      "Anzisha kozi yako ya kwanza kwa kitufe cha Kozi mpya hapo juu.",
                      "Create your first course with the New course button above.",
                    )
              }
            />
          ) : (
            <ul className="divide-y rounded-2xl border bg-white">
              {courses.data.items.map((v) => {
                const units = v.public_outline?.length ?? 0;
                return (
                  <li key={v.id}>
                    <Link href={`/studio/kozi/${v.id}`} className="flex items-center gap-4 p-3 hover:bg-muted sm:p-4">
                      <CourseCover version={v} className="hidden w-28 shrink-0 rounded-lg sm:block" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-heading text-lg font-bold text-usiku">
                          {v.title ?? tr("Toleo jipya lisilo na jina", "New untitled edition")}
                        </span>
                        <span className="block text-sm text-muted-foreground">
                          {tr(
                            `Toleo la ${v.version_number}, sehemu ${units}, ${price(v)}`,
                            `Edition ${v.version_number}, ${units} ${units === 1 ? "unit" : "units"}, ${price(v)}`,
                          )}
                        </span>
                      </span>
                      <StatusBadge status={v.status} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>
    </Page>
  );
}
