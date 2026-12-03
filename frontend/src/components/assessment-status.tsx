"use client";

import { tr } from "@/lib/i18n";
import { SUBMISSION, percent } from "@/lib/sw";
import type { MyAssessment } from "@/lib/types";
import { cn } from "@/lib/utils";

type Tone = "danger" | "warning" | "success" | "info" | "neutral";

/**
 * One status per assessment, as the product definition lists them: outstanding required work is
 * red with a text label, optional work stays neutral, and nothing relies on colour alone.
 */
export function assessmentStatus(m: MyAssessment): { label: string; tone: Tone } {
  const a = m.assessment;
  const s = m.latest_submission;
  const overdue = a.deadline !== null && new Date(a.deadline).getTime() < Date.now();
  if (m.locked) return { label: tr("Imefungwa", "Locked"), tone: "neutral" };
  if (s?.status === "revision_requested") return { label: SUBMISSION.revision_requested, tone: "warning" };
  if (s?.status === "awaiting_review") return { label: SUBMISSION.awaiting_review, tone: "info" };
  if (a.required && !a.requirement_met) {
    if (s?.status === "graded") {
      return a.can_submit
        ? { label: tr(`Hujafaulu (${percent(s.score_percent)}), jaribu tena`, `Not passed (${percent(s.score_percent)}), try again`), tone: "danger" }
        : { label: tr(`Hujafaulu (${percent(s.score_percent)})`, `Not passed (${percent(s.score_percent)})`), tone: "neutral" };
    }
    if (overdue && !a.can_submit) return { label: tr("Muda umepita", "Deadline passed"), tone: "danger" };
    return { label: tr("Ya lazima, haijafanywa", "Required, not done"), tone: "danger" };
  }
  if (s?.status === "graded") return { label: tr(`Imepewa alama ${percent(s.score_percent)}`, `Graded ${percent(s.score_percent)}`), tone: "success" };
  if (s?.status === "stored_ungraded") return { label: tr("Imehifadhiwa bila alama", "Saved without a grade"), tone: "success" };
  if (s) return { label: tr("Imekamilika", "Completed"), tone: "success" };
  return { label: tr("Si ya lazima", "Optional"), tone: "neutral" };
}

const TONES: Record<Tone, string> = {
  danger: "border-destructive/40 bg-destructive/5 text-destructive",
  warning: "border-warning/40 bg-warning/5 text-warning",
  success: "border-success/40 bg-success/5 text-success",
  info: "border-primary/40 bg-anga text-primary",
  neutral: "border-border bg-muted text-muted-foreground",
};

export function AssessmentStatusBadge({ item }: { item: MyAssessment }) {
  const { label, tone } = assessmentStatus(item);
  return (
    <span className={cn("inline-flex w-fit items-center rounded-full border px-2.5 py-0.5 text-sm font-semibold", TONES[tone])}>
      {label}
    </span>
  );
}
