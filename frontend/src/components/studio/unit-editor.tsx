"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowDown, ArrowUp, ClipboardCheck, FileText, Pencil, PlayCircle, Plus, Trash2 } from "@/components/icons";
import { ApiError, api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { ASSESSMENT, RESOURCE, errorText } from "@/lib/sw";
import type { Assessment, Resource, Unit } from "@/lib/types";
import { ErrorState } from "@/components/states";
import { AssessmentDialog } from "@/components/studio/assessment-dialog";
import { Confirm } from "@/components/studio/confirm";
import { ResourceDialog } from "@/components/studio/resource-dialog";
import { UnitTools } from "@/components/studio/unit-tools";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";

export function UnitEditor({
  unit,
  number,
  isFirst,
  isLast,
  onChanged,
}: {
  unit: Unit;
  number: number;
  isFirst: boolean;
  isLast: boolean;
  onChanged: () => void;
}) {
  const queryClient = useQueryClient();
  const resources = useApi<Resource[]>(`/units/${unit.id}/resources`);
  const assessments = useApi<Assessment[]>(`/units/${unit.id}/assessments`);
  const [title, setTitle] = useState(unit.title);
  const [resourceDialog, setResourceDialog] = useState<{ resource?: Resource } | null>(null);
  const [assessmentDialog, setAssessmentDialog] = useState<{ assessment?: Assessment } | null>(null);

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: [`/units/${unit.id}/resources`] });
    queryClient.invalidateQueries({ queryKey: [`/units/${unit.id}/assessments`] });
    onChanged();
  };

  const [saving, setSaving] = useState(false);

  async function patch(body: Record<string, unknown>, done?: string) {
    if (saving) return;
    setSaving(true);
    try {
      await api(`/units/${unit.id}`, { method: "PATCH", body });
      if (done) toast.success(done);
      onChanged();
    } catch (e) {
      toast.error(errorText(e));
      setTitle(unit.title);
    } finally {
      setSaving(false);
    }
  }

  async function remove(path: string, done: string) {
    try {
      await api(path, { method: "DELETE" });
      toast.success(done);
      refresh();
    } catch (e) {
      // 409 here means learner history references it (non-negotiable rule 4: history is never deleted).
      toast.error(
        e instanceof ApiError && e.status === 409
          ? tr(
              "Haiwezi kufutwa kwa sababu wanafunzi wameshaitumia. Historia yao inahifadhiwa.",
              "It cannot be deleted because learners have already used it. Their history is kept.",
            )
          : errorText(e),
      );
    }
  }

  return (
    <section className="rounded-2xl border bg-white">
      <header className="flex flex-wrap items-center gap-3 border-b p-4">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-usiku font-heading text-sm font-bold text-white">
          {number}
        </span>
        <Input
          aria-label={tr(`Jina la sehemu ya ${number}`, `Name of unit ${number}`)}
          className="h-10 min-w-48 flex-1 border-transparent font-heading text-lg font-bold text-usiku hover:border-input focus:border-primary"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={() => title.trim() && title.trim() !== unit.title && patch({ title: title.trim() }, tr("Jina limehifadhiwa.", "Name saved."))}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
        />
        <label className="flex items-center gap-2 text-sm">
          {tr("Ya lazima", "Required")}
          <Switch checked={unit.required} disabled={saving} onCheckedChange={(v) =>
              patch({ required: v }, v ? tr("Sehemu sasa ni ya lazima.", "The unit is now required.") : tr("Sehemu sasa si ya lazima.", "The unit is now optional."))
            } />
        </label>
        <div className="flex">
          <Button variant="ghost" size="icon-lg" aria-label={tr("Sogeza juu", "Move up")} disabled={isFirst || saving} onClick={() => patch({ position: unit.position - 1 }, tr("Sehemu imesogezwa juu.", "Unit moved up."))}>
            <ArrowUp />
          </Button>
          <Button variant="ghost" size="icon-lg" aria-label={tr("Sogeza chini", "Move down")} disabled={isLast || saving} onClick={() => patch({ position: unit.position + 1 }, tr("Sehemu imesogezwa chini.", "Unit moved down."))}>
            <ArrowDown />
          </Button>
          <Confirm
            trigger={
              <Button variant="ghost" size="icon-lg" aria-label={tr(`Futa sehemu ya ${number}`, `Delete unit ${number}`)}>
                <Trash2 />
              </Button>
            }
            title={tr("Futa sehemu hii?", "Delete this unit?")}
            description={tr(
              `Sehemu "${unit.title}" na masomo yake yote yatafutwa. Hili haliwezi kutenduliwa.`,
              `The unit "${unit.title}" and all its lessons will be deleted. This cannot be undone.`,
            )}
            action={tr("Futa sehemu", "Delete unit")}
            destructive
            onConfirm={() => remove(`/units/${unit.id}`, tr("Sehemu imefutwa.", "Unit deleted."))}
          />
        </div>
      </header>

      <div className="p-4">
        {resources.isPending || assessments.isPending ? (
          <Skeleton className="h-16 w-full" />
        ) : resources.isError || assessments.isError ? (
          <ErrorState error={resources.error ?? assessments.error} retry={refresh} />
        ) : (
          <>
            {resources.data.length === 0 && assessments.data.length === 0 && (
              <p className="pb-3 text-sm text-muted-foreground">
                {tr(
                  "Sehemu hii ni tupu. Ongeza angalau somo moja ili kozi iweze kuchapishwa.",
                  "This unit is empty. Add at least one lesson so the course can be published.",
                )}
              </p>
            )}
            <ul className="space-y-1.5">
              {resources.data.map((r) => (
                <li key={r.id} className="flex items-center gap-3 rounded-xl bg-muted/60 px-3 py-2">
                  {r.type === "text" || r.type === "pdf" ? (
                    <FileText className="size-4 shrink-0 text-primary" />
                  ) : (
                    <PlayCircle className="size-4 shrink-0 text-primary" />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{r.title}</span>
                    <span className="block text-xs text-muted-foreground">{RESOURCE[r.type]}</span>
                  </span>
                  <Button variant="ghost" size="icon-lg" aria-label={tr(`Hariri ${r.title}`, `Edit ${r.title}`)} onClick={() => setResourceDialog({ resource: r })}>
                    <Pencil />
                  </Button>
                  <Confirm
                    trigger={
                      <Button variant="ghost" size="icon-lg" aria-label={tr(`Futa ${r.title}`, `Delete ${r.title}`)}>
                        <Trash2 />
                      </Button>
                    }
                    title={tr("Futa somo hili?", "Delete this lesson?")}
                    description={tr(`"${r.title}" litaondolewa kwenye sehemu hii.`, `"${r.title}" will be removed from this unit.`)}
                    action={tr("Futa somo", "Delete lesson")}
                    destructive
                    onConfirm={() => remove(`/resources/${r.id}`, tr("Somo limefutwa.", "Lesson deleted."))}
                  />
                </li>
              ))}
              {assessments.data.map((a) => (
                <li key={a.id} className="flex items-center gap-3 rounded-xl bg-anga px-3 py-2">
                  <ClipboardCheck className="size-4 shrink-0 text-zambarau" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{a.title}</span>
                    <span className="block text-xs text-muted-foreground">
                      {ASSESSMENT[a.type]}
                      {a.required ? tr(", ya lazima", ", required") : tr(", si ya lazima", ", optional")}
                      {a.type === "mcq"
                        ? tr(
                            `, maswali ${a.questions.length}`,
                            `, ${a.questions.length} ${a.questions.length === 1 ? "question" : "questions"}`,
                          )
                        : ""}
                      {a.submission_count > 0
                        ? tr(
                            `, mawasilisho ${a.submission_count}`,
                            `, ${a.submission_count} ${a.submission_count === 1 ? "submission" : "submissions"}`,
                          )
                        : ""}
                    </span>
                  </span>
                  <Button variant="ghost" size="icon-lg" aria-label={tr(`Hariri ${a.title}`, `Edit ${a.title}`)} onClick={() => setAssessmentDialog({ assessment: a })}>
                    <Pencil />
                  </Button>
                  <Confirm
                    trigger={
                      <Button variant="ghost" size="icon-lg" aria-label={tr(`Futa ${a.title}`, `Delete ${a.title}`)} disabled={a.submission_count > 0}>
                        <Trash2 />
                      </Button>
                    }
                    title={tr("Futa kazi hii?", "Delete this assessment?")}
                    description={tr(`"${a.title}" itaondolewa kwenye sehemu hii.`, `"${a.title}" will be removed from this unit.`)}
                    action={tr("Futa kazi", "Delete assessment")}
                    destructive
                    onConfirm={() => remove(`/assessments/${a.id}`, tr("Kazi imefutwa.", "Assessment deleted."))}
                  />
                </li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="outline" className="h-10 px-3.5" onClick={() => setResourceDialog({})}>
                <Plus /> {tr("Ongeza somo", "Add lesson")}
              </Button>
              <Button variant="outline" className="h-10 px-3.5" onClick={() => setAssessmentDialog({})}>
                <Plus /> {tr("Ongeza kazi", "Add assessment")}
              </Button>
            </div>
            <UnitTools unitId={unit.id} />
          </>
        )}
      </div>

      {resourceDialog && (
        <ResourceDialog
          key={resourceDialog.resource?.id ?? "new"}
          unitId={unit.id}
          resource={resourceDialog.resource}
          open
          onOpenChange={(o) => !o && setResourceDialog(null)}
          onSaved={refresh}
        />
      )}
      {assessmentDialog && (
        <AssessmentDialog
          key={assessmentDialog.assessment?.id ?? "new"}
          unitId={unit.id}
          assessment={assessmentDialog.assessment}
          open
          onOpenChange={(o) => !o && setAssessmentDialog(null)}
          onSaved={refresh}
        />
      )}
    </section>
  );
}
