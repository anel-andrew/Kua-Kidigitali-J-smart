"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, CircleAlert, Eye, Plus, Sparkles } from "@/components/icons";
import { ApiError, api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { date, errorText, fieldErrors, percent } from "@/lib/sw";
import type { KnowledgeStatusResponse, Unit, Version, VersionAnalytics, VersionSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CourseCover } from "@/components/course-card";
import { ErrorState, FieldError, Page, usePageTitle } from "@/components/states";
import { AssignTutors } from "@/components/studio/assign-tutors";
import { Confirm } from "@/components/studio/confirm";
import { Roster } from "@/components/studio/roster";
import { TutorChat } from "@/components/tutor-chat";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { useAuth } from "@/lib/auth";
import { Stat, StatusBadge } from "@/components/studio/stat";
import { UnitEditor } from "@/components/studio/unit-editor";
import { Upload } from "@/components/studio/upload";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

// A function, not a constant, so the text follows the active language.
const publishFix = (): Record<string, string> => ({
  title: tr("Weka jina la kozi kwenye kichupo cha Maelezo.", "Give the course a name on the Details tab."),
  price_tzs: tr(
    "Rekebisha bei: kozi ya kulipia ianzie TSh 500, na ya bure iwe 0.",
    "Fix the price: a paid course starts at TSh 500, and a free one is 0.",
  ),
  units: tr(
    "Ongeza angalau sehemu moja. Kozi ya sehemu moja iwe na sehemu moja tu.",
    "Add at least one unit. A single-unit course must have exactly one unit.",
  ),
  resources: tr("Kila sehemu iwe na angalau somo moja.", "Every unit needs at least one lesson."),
});

function Details({ version, onSaved }: { version: VersionSummary; onSaved: () => void }) {
  const [title, setTitle] = useState(version.title ?? "");
  const [description, setDescription] = useState(version.description ?? "");
  const [tags, setTags] = useState(version.tags.join(", "));
  const [paid, setPaid] = useState(version.access_type === "paid");
  const [amount, setAmount] = useState(version.price_tzs ? String(version.price_tzs) : "");
  const [structure, setStructure] = useState(version.structure);
  const [notes, setNotes] = useState(version.release_notes ?? "");
  const [thumbnail, setThumbnail] = useState(version.thumbnail_file_id);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (paid && !(Number(amount) >= 500)) {
      setErrors({ price_tzs: tr("Weka bei ya TSh 500 au zaidi.", "Enter a price of TSh 500 or more.") });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await api<Version>(`/versions/${version.id}`, {
        method: "PATCH",
        body: {
          title: title.trim() || null,
          description: description.trim() || null,
          tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
          access_type: paid ? "paid" : "free",
          price_tzs: paid ? Number(amount) || 0 : 0,
          structure,
          release_notes: notes.trim() || null,
          thumbnail_file_id: thumbnail,
        },
      });
      toast.success(tr("Maelezo yamehifadhiwa.", "Details saved."));
      onSaved();
    } catch (err) {
      setErrors(fieldErrors(err));
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const choice = (on: boolean) =>
    cn("rounded-xl border-2 px-4 py-2.5 font-semibold", on ? "border-primary bg-anga" : "border-border hover:border-input");

  return (
    <form onSubmit={save} className="grid gap-8 lg:grid-cols-[1fr_20rem]">
      <div className="space-y-5">
        <div>
          <Label htmlFor="d-title">{tr("Jina la kozi", "Course name")}</Label>
          <Input id="d-title" className="mt-1.5 h-11" value={title} onChange={(e) => setTitle(e.target.value)} />
          <FieldError message={errors.title} />
        </div>
        <div>
          <Label htmlFor="d-desc">{tr("Maelezo mafupi", "Short description")}</Label>
          <Textarea id="d-desc" rows={4} className="mt-1.5" value={description} onChange={(e) => setDescription(e.target.value)} />
          <p className="mt-1 text-sm text-muted-foreground">
            {tr(
              "Yanaonekana kwenye katalogi. Mweleze mjasiriamali atakachoweza kufanya baada ya kozi.",
              "Shown in the catalogue. Tell the entrepreneur what they will be able to do after the course.",
            )}
          </p>
        </div>
        <div>
          <Label htmlFor="d-tags">{tr("Mada, zitenganishe kwa koma", "Topics, separated by commas")}</Label>
          <Input id="d-tags" className="mt-1.5 h-11" placeholder={tr("mauzo, whatsapp", "sales, whatsapp")} value={tags} onChange={(e) => setTags(e.target.value)} />
        </div>
        <fieldset>
          <legend className="text-sm font-medium">{tr("Muundo", "Structure")}</legend>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <button type="button" aria-pressed={structure === "modular"} className={choice(structure === "modular")} onClick={() => setStructure("modular")}>
              {tr("Sehemu nyingi", "Several units")}
            </button>
            <button type="button" aria-pressed={structure === "standalone"} className={choice(structure === "standalone")} onClick={() => setStructure("standalone")}>
              {tr("Sehemu moja", "Single unit")}
            </button>
          </div>
        </fieldset>
        <fieldset>
          <legend className="text-sm font-medium">{tr("Bei", "Price")}</legend>
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <button type="button" aria-pressed={!paid} className={choice(!paid)} onClick={() => setPaid(false)}>
              {tr("Bure", "Free")}
            </button>
            <button type="button" aria-pressed={paid} className={choice(paid)} onClick={() => setPaid(true)}>
              {tr("Ya kulipia", "Paid")}
            </button>
            {paid && (
              <Input
                type="number"
                min={500}
                step={100}
                aria-label={tr("Bei kwa shilingi", "Price in shillings")}
                placeholder="TSh"
                className="h-11 w-40"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            )}
          </div>
          <FieldError message={errors.price_tzs} />
          <p className="mt-1 text-sm text-muted-foreground">
            {tr(
              "Waliokwishanunua wanabaki na kozi hata ukibadilisha bei.",
              "Learners who have already bought the course keep it even if you change the price.",
            )}
          </p>
        </fieldset>
        {version.version_number > 1 && (
          <div>
            <Label htmlFor="d-notes">{tr("Mapya katika toleo hili", "What is new in this edition")}</Label>
            <Textarea id="d-notes" rows={3} className="mt-1.5" value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
        )}
        <Button type="submit" className="h-11 px-6" loading={busy} disabled={busy}>
          {busy ? tr("Inahifadhi...", "Saving...") : tr("Hifadhi maelezo", "Save details")}
        </Button>
      </div>
      <div>
        <p className="text-sm font-medium">{tr("Picha ya kozi", "Course image")}</p>
        <CourseCover version={version} className="mt-1.5 rounded-xl border" />
        <div className="mt-3">
          <Upload
            purpose="thumbnail"
            accept="image/png,image/jpeg,image/webp"
            label={tr("Pakia picha (hadi MB 5)", "Upload an image (up to 5 MB)")}
            current={
              thumbnail
                ? tr("Picha imewekwa. Hifadhi maelezo kuitumia.", "Image added. Save the details to use it.")
                : tr("Bila picha, kozi inapata kanga yake", "Without an image, the course gets its own kanga pattern")
            }
            onUploaded={(f) => setThumbnail(f.id)}
          />
        </div>
      </div>
    </form>
  );
}

function Content({ versionId, standalone, onChanged }: { versionId: string; standalone: boolean; onChanged: () => void }) {
  const queryClient = useQueryClient();
  const units = useApi<Unit[]>(`/versions/${versionId}/units`);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const list = (units.data ?? []).slice().sort((a, b) => a.position - b.position);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: [`/versions/${versionId}/units`] });
    onChanged();
  };

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api<Unit>(`/versions/${versionId}/units`, { method: "POST", body: { title: title.trim() } });
      toast.success(tr("Sehemu imeongezwa.", "Unit added."));
      setTitle("");
      refresh();
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (units.isPending) return <Skeleton className="h-40 w-full" />;
  if (units.isError) return <ErrorState error={units.error} retry={() => units.refetch()} />;
  const full = standalone && list.length >= 1;

  return (
    <div className="space-y-4">
      {list.map((u, i) => (
        <UnitEditor key={u.id} unit={u} number={i + 1} isFirst={i === 0} isLast={i === list.length - 1} onChanged={refresh} />
      ))}
      {full ? (
        <p className="text-sm text-muted-foreground">
          {tr(
            "Kozi ya sehemu moja ina sehemu moja tu. Badilisha muundo kwenye Maelezo ili kuongeza nyingine.",
            "A single-unit course has only one unit. Change the structure under Details to add another.",
          )}
        </p>
      ) : (
        <form onSubmit={add} className="flex flex-wrap gap-2 rounded-2xl border-2 border-dashed border-input p-4">
          <label htmlFor="new-unit" className="sr-only">
            {tr("Jina la sehemu mpya", "Name of the new unit")}
          </label>
          <Input
            id="new-unit"
            className="h-11 min-w-56 flex-1 bg-white"
            placeholder={list.length ? tr("Jina la sehemu inayofuata", "Name of the next unit") : tr("Jina la sehemu ya kwanza", "Name of the first unit")}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Button type="submit" className="h-11 px-4" loading={busy} disabled={busy || !title.trim()}>
            <Plus /> {tr("Ongeza sehemu", "Add unit")}
          </Button>
        </form>
      )}
    </div>
  );
}

function Analytics({ versionId }: { versionId: string }) {
  const stats = useApi<VersionAnalytics>(`/versions/${versionId}/analytics`);
  if (stats.isPending) return <Skeleton className="h-40 w-full" />;
  if (stats.isError) return <ErrorState error={stats.error} retry={() => stats.refetch()} />;
  const s = stats.data;
  return (
    <div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={tr("Waliojiunga", "Enrolled")} value={s.enrollments} />
        <Stat label={tr("Kiwango cha kumaliza", "Completion rate")} value={percent(s.completion_rate)} />
        <Stat label={tr("Kazi za lazima zilizowasilishwa", "Required assessments submitted")} value={percent(s.submission_rate)} />
        <Stat
          label={tr("Wastani wa alama", "Average grade")}
          value={percent(s.average_grade)}
          note={tr(
            `Kazi ${s.graded_count} zimepewa alama`,
            `${s.graded_count} ${s.graded_count === 1 ? "submission" : "submissions"} graded`,
          )}
        />
      </div>
      <h2 className="mt-10 text-2xl font-extrabold text-usiku">{tr("Kazi moja moja", "Assessment by assessment")}</h2>
      {s.assessments.length === 0 ? (
        <p className="mt-3 text-muted-foreground">{tr("Kozi hii haina kazi zinazopewa alama bado.", "This course has no graded assessments yet.")}</p>
      ) : (
        <div className="mt-4 space-y-4">
          {s.assessments.map((a) => (
            <section key={a.assessment_id} className="rounded-2xl border bg-white p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-lg font-bold text-usiku">{a.title}</h3>
                <p className="text-sm text-muted-foreground">
                  {tr(
                    `Wastani ${percent(a.average_grade)}, waliofaulu ${percent(a.pass_rate)}, mawasilisho ${a.graded_count}`,
                    `Average ${percent(a.average_grade)}, passed ${percent(a.pass_rate)}, submissions ${a.graded_count}`,
                  )}
                </p>
              </div>
              {a.questions.length > 0 && (
                <ul className="mt-4 space-y-3">
                  {a.questions.map((q) => (
                    <li key={q.question_id}>
                      <div className="flex justify-between gap-4 text-sm">
                        <span>{q.text}</span>
                        <span className="shrink-0 font-semibold">
                          {q.correct_rate === null
                            ? tr("Hajajibiwa", "Not answered yet")
                            : tr(`${Math.round(q.correct_rate)}% walipata`, `${Math.round(q.correct_rate)}% got it right`)}
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted">
                        <div
                          className={cn("h-full rounded-full", (q.correct_rate ?? 0) < 50 ? "bg-warning" : "bg-primary")}
                          style={{ width: `${q.correct_rate ?? 0}%` }}
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

function Knowledge({ versionId }: { versionId: string }) {
  const queryClient = useQueryClient();
  const status = useApi<KnowledgeStatusResponse>(`/versions/${versionId}/knowledge-status`);
  const [busy, setBusy] = useState(false);
  const k = status.data;

  async function reindex() {
    setBusy(true);
    try {
      await api(`/versions/${versionId}/knowledge-reindex`, { method: "POST" });
      toast.success(tr("Msaidizi wa AI amesasishwa na masomo ya sasa.", "The AI tutor has been updated with the current lessons."));
    } catch (e) {
      toast.error(
        e instanceof ApiError && e.code === "PROVIDER_UNAVAILABLE"
          ? tr(
              "Huduma ya AI haijaunganishwa au haipatikani. Jaribu tena baadaye.",
              "The AI service is not connected or is unavailable. Try again later.",
            )
          : errorText(e),
      );
    } finally {
      setBusy(false);
      queryClient.invalidateQueries({ queryKey: [`/versions/${versionId}/knowledge-status`] });
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-4 rounded-2xl border bg-white p-4">
      <Sparkles className="size-5 text-zambarau" />
      <div className="min-w-48 flex-1">
        <p className="font-semibold">{tr("Msaidizi wa AI wa kozi hii", "AI tutor for this course")}</p>
        <p className="text-sm text-muted-foreground">
          {status.isError
            ? tr("Hatukuweza kusoma hali ya msaidizi. Pakia upya ukurasa.", "We could not read the tutor's status. Reload the page.")
            : !k
            ? tr("Inakagua...", "Checking...")
            : k.status === "ready"
              ? tr(
                  `Amejifunza masomo ${k.ready_count}${k.indexed_at ? `, mara ya mwisho ${date(k.indexed_at, true)}` : ""}.${k.failed_count ? ` Masomo ${k.failed_count} hayakusomeka (PDF hazisomwi bado).` : ""}`,
                  `It has learned ${k.ready_count} ${k.ready_count === 1 ? "lesson" : "lessons"}${k.indexed_at ? `, last updated ${date(k.indexed_at, true)}` : ""}.${k.failed_count ? ` ${k.failed_count} ${k.failed_count === 1 ? "lesson" : "lessons"} could not be read (PDFs are not read yet).` : ""}`,
                )
              : k.status === "failed"
                ? tr("Jaribio la mwisho la kusasisha lilishindikana.", "The last update attempt failed.")
                : tr("Bado hajajifunza masomo ya kozi hii.", "It has not learned this course's lessons yet.")}{" "}
          {tr("Sasisha kila unapohariri masomo.", "Update it whenever you edit the lessons.")}
        </p>
      </div>
      <Sheet>
        <SheetTrigger asChild>
          <Button variant="ghost" className="h-10 px-4">
            {tr("Mjaribu", "Test it")}
          </Button>
        </SheetTrigger>
        <SheetContent side="right" className="flex w-full flex-col gap-0 p-0 sm:max-w-md">
          <SheetHeader className="border-b">
            <SheetTitle className="font-heading text-usiku">{tr("Jaribu msaidizi wa kozi hii", "Test this course's AI tutor")}</SheetTitle>
            <SheetDescription>
              {tr(
                "Uliza kama mwanafunzi angeuliza. Asipojibu, ongeza maelezo au maandishi ya video kwenye somo husika.",
                "Ask what a learner would ask. Where it cannot answer, add a description or transcript to that lesson.",
              )}
            </SheetDescription>
          </SheetHeader>
          <TutorChat versionId={versionId} />
        </SheetContent>
      </Sheet>
      <Button variant="outline" className="h-10 px-4" onClick={reindex} loading={busy} disabled={busy}>
        {busy ? tr("Inasasisha...", "Updating...") : tr("Sasisha msaidizi", "Update tutor")}
      </Button>
    </div>
  );
}

export default function CourseBuilderPage() {
  const admin = useAuth().user?.role === "super_admin";
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const version = useApi<VersionSummary>(`/versions/${id}`);
  usePageTitle(version.data?.title);
  const [publishErrors, setPublishErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: [`/versions/${id}`] });
    queryClient.invalidateQueries({ queryKey: ["/staff/courses"] });
  };

  if (version.isPending) {
    return (
      <Page>
        <Skeleton className="h-12 w-2/3" />
        <Skeleton className="mt-6 h-64 w-full" />
      </Page>
    );
  }
  if (version.isError) {
    return (
      <Page>
        <ErrorState error={version.error} retry={() => version.refetch()} />
      </Page>
    );
  }
  const v = version.data;

  async function publish() {
    setBusy(true);
    setPublishErrors([]);
    try {
      await api<Version>(`/versions/${id}/publish`, { method: "POST" });
      toast.success(tr("Kozi imechapishwa. Sasa inaonekana kwenye katalogi.", "Course published. It now appears in the catalogue."));
      refresh();
    } catch (e) {
      if (e instanceof ApiError && e.code === "PUBLISH_VALIDATION_FAILED") {
        const fixes = publishFix();
        const fields = e.fieldErrors;
        setPublishErrors(Object.keys(fields).map((k) => fixes[k] ?? fields[k]));
      } else toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function archive() {
    try {
      await api<Version>(`/versions/${id}/archive`, { method: "POST" });
      toast.success(
        tr(
          "Toleo limeondolewa kwenye katalogi. Waliolinunua wanabaki nalo.",
          "Edition removed from the catalogue. Learners who bought it keep it.",
        ),
      );
      refresh();
    } catch (e) {
      toast.error(errorText(e));
    }
  }

  async function newEdition() {
    try {
      const next = await api<Version>(`/courses/${v.course_id}/versions`, { method: "POST" });
      toast.success(tr(`Toleo la ${next.version_number} limeanzishwa likiwa tupu.`, `Edition ${next.version_number} has been started blank.`));
      router.push(`/studio/kozi/${next.id}`);
    } catch (e) {
      toast.error(errorText(e));
    }
  }

  return (
    <Page>
      <Link href="/studio" className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-primary">
        <ArrowLeft className="size-4" /> Studio
      </Link>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-4 pb-6">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={v.status} />
            <span className="text-sm text-muted-foreground">{tr(`Toleo la ${v.version_number}`, `Edition ${v.version_number}`)}</span>
          </div>
          <h1 className="mt-2 text-3xl font-extrabold text-usiku sm:text-4xl">{v.title ?? tr("Toleo jipya lisilo na jina", "Untitled new edition")}</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {admin && <AssignTutors courseId={v.course_id} />}
          {v.status === "published" && (
            <Button variant="ghost" className="h-11 px-4" asChild>
              <Link href={`/kozi/${v.id}`}>
                <Eye /> {tr("Tazama kama mwanafunzi", "View as a learner")}
              </Link>
            </Button>
          )}
          {v.status === "draft" && (
            <Button className="h-11 px-5" onClick={publish} loading={busy} disabled={busy}>
              {busy ? tr("Inakagua...", "Checking...") : tr("Chapisha kozi", "Publish course")}
            </Button>
          )}
          {v.status !== "draft" && (
            <Confirm
              trigger={
                <Button variant="outline" className="h-11 px-4">
                  <Plus /> {tr("Toleo jipya", "New edition")}
                </Button>
              }
              title={tr("Anzisha toleo jipya?", "Start a new edition?")}
              description={tr(
                "Toleo jipya linaanza tupu: masomo, kazi, jina, picha na bei vinawekwa upya. Linanunuliwa kivyake, na waliopo wanabaki na toleo lao.",
                "A new edition starts blank: lessons, assessments, name, image and price are set afresh. It is bought separately, and existing learners keep their edition.",
              )}
              action={tr("Anzisha toleo jipya", "Start new edition")}
              onConfirm={newEdition}
            />
          )}
          {v.status === "published" && (
            <Confirm
              trigger={
                <Button variant="outline" className="h-11 px-4">
                  {tr("Ondoa kwenye katalogi", "Remove from catalogue")}
                </Button>
              }
              title={tr("Ondoa toleo hili kwenye katalogi?", "Remove this edition from the catalogue?")}
              description={tr(
                "Wanafunzi wapya hawataliona. Waliokwishajiunga au kununua wanabaki na masomo, maendeleo na alama zao.",
                "New learners will not see it. Those who have already enrolled or bought it keep their lessons, progress and grades.",
              )}
              action={tr("Ondoa kwenye katalogi", "Remove from catalogue")}
              onConfirm={archive}
            />
          )}
        </div>
      </div>

      {publishErrors.length > 0 && (
        <div role="alert" className="mb-6 rounded-2xl border-2 border-warning/40 bg-warning/5 p-5">
          <p className="flex items-center gap-2 font-semibold">
            <CircleAlert className="size-5 text-warning" /> {tr("Rekebisha haya kabla ya kuchapisha", "Fix these before publishing")}
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-9 text-sm">
            {publishErrors.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}

      <Tabs defaultValue="maudhui">
        <TabsList className="h-11 max-w-full justify-start overflow-x-auto">
          <TabsTrigger value="maudhui" className="px-4">{tr("Maudhui", "Content")}</TabsTrigger>
          <TabsTrigger value="maelezo" className="px-4">{tr("Maelezo", "Details")}</TabsTrigger>
          <TabsTrigger value="wanafunzi" className="px-4">{tr("Wanafunzi", "Learners")}</TabsTrigger>
          <TabsTrigger value="takwimu" className="px-4">{tr("Takwimu", "Analytics")}</TabsTrigger>
        </TabsList>
        <TabsContent value="maudhui" className="space-y-4 pt-6">
          <Content versionId={v.id} standalone={v.structure === "standalone"} onChanged={refresh} />
          <Knowledge versionId={v.id} />
        </TabsContent>
        <TabsContent value="maelezo" forceMount className="pt-6 data-[state=inactive]:hidden">
          <Details key={v.updated_at} version={v} onSaved={refresh} />
        </TabsContent>
        <TabsContent value="wanafunzi" className="pt-6">
          <Roster versionId={v.id} />
        </TabsContent>
        <TabsContent value="takwimu" className="pt-6">
          <Analytics versionId={v.id} />
        </TabsContent>
      </Tabs>
    </Page>
  );
}
