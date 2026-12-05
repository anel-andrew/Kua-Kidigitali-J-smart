"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "@/components/icons";
import { api } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { ASSESSMENT, errorText } from "@/lib/sw";
import type { Assessment, AssessmentType } from "@/lib/types";
import { cn } from "@/lib/utils";
import { FieldError } from "@/components/states";
import { atLeast, clearOnInput, focusFirstInvalid, problems, required as filled } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

type Option = { text: string; correct: boolean };
type Q = { text: string; points: number; options: Option[] };

const blankQuestion = (): Q => ({
  text: "",
  points: 1,
  options: [
    { text: "", correct: true },
    { text: "", correct: false },
  ],
});

// A function, not a constant, so the text follows the active language.
const typeHelp = (type: AssessmentType): string =>
  ({
    mcq: tr("Maswali ya kuchagua. Yanasahihishwa papo hapo.", "Multiple-choice questions. Marked instantly."),
    practical: tr(
      "Mwanafunzi anapakia faili au kiungo. Unaipitia na kutoa mrejesho.",
      "The learner uploads a file or a link. You review it and give feedback.",
    ),
    exercise: tr(
      "Zoezi la kujifanyia. Halina uwasilishaji wala alama.",
      "A self-practice exercise. It has no submission and no grade.",
    ),
  })[type];

/** datetime-local works in the browser's local time; the API speaks UTC ISO 8601. */
const toLocalInput = (iso: string | null) => {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export function AssessmentDialog({
  unitId,
  assessment,
  open,
  onOpenChange,
  onSaved,
}: {
  unitId: string;
  assessment?: Assessment;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const a = assessment;
  const [type, setType] = useState<AssessmentType>(a?.type ?? "mcq");
  const [title, setTitle] = useState(a?.title ?? "");
  const [instructions, setInstructions] = useState(a?.instructions ?? "");
  const [required, setRequired] = useState(a?.required ?? true);
  const [graded, setGraded] = useState(a?.graded ?? true);
  const [review, setReview] = useState(a?.review_required ?? true);
  const [passMark, setPassMark] = useState(a?.pass_mark?.toString() ?? "");
  const [maxAttempts, setMaxAttempts] = useState(a?.max_attempts?.toString() ?? "");
  const [deadline, setDeadline] = useState(toLocalInput(a?.deadline ?? null));
  const [questions, setQuestions] = useState<Q[]>(
    a?.questions.length
      ? a.questions.map((q) => ({
          text: q.text,
          points: q.points,
          options: q.options.map((o) => ({ text: o.text, correct: q.correct_option_ids.includes(o.id) })),
        }))
      : [blankQuestion()],
  );
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const patchQ = (i: number, change: Partial<Q>) => setQuestions((qs) => qs.map((q, n) => (n === i ? { ...q, ...change } : q)));
  const patchO = (i: number, j: number, change: Partial<Option>) =>
    patchQ(i, { options: questions[i].options.map((o, n) => (n === j ? { ...o, ...change } : o)) });

  function problem(): string | null {
    if (type !== "mcq") return null;
    for (const [i, q] of questions.entries()) {
      const n = i + 1;
      if (!q.text.trim()) return tr(`Swali la ${n} halina maandishi.`, `Question ${n} has no text.`);
      if (q.options.some((o) => !o.text.trim())) return tr(`Swali la ${n} lina chaguo tupu.`, `Question ${n} has an empty option.`);
      if (!q.options.some((o) => o.correct)) return tr(`Weka alama kwenye jibu sahihi la swali la ${n}.`, `Mark the correct answer for question ${n}.`);
    }
    return null;
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      title: [filled(title)],
      pass_mark: [passMark !== "" && (Number(passMark) < 0 || Number(passMark) > 100) ? tr("Weka namba kati ya 0 na 100.", "Enter a number from 0 to 100.") : undefined],
      max_attempts: [atLeast(maxAttempts, 1)],
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    const issue = problem();
    if (issue) {
      toast.error(issue);
      return;
    }
    const isGraded = type === "exercise" ? false : graded;
    const body: Record<string, unknown> = {
      title: title.trim(),
      instructions: instructions.trim() || null,
      required,
    };
    if (type !== "exercise") {
      body.graded = isGraded;
      body.pass_mark = isGraded && passMark !== "" ? Number(passMark) : null;
      body.max_attempts = maxAttempts !== "" ? Number(maxAttempts) : null;
      // An unchanged deadline is left out: the API only accepts deadlines in the future.
      const iso = deadline ? new Date(deadline).toISOString() : null;
      if (!a || toLocalInput(a.deadline) !== deadline) body.deadline = iso;
    }
    if (type === "practical") {
      body.review_required = isGraded ? true : review;
      body.notify_tutor = true;
    }
    if (type === "mcq") {
      body.questions = questions.map((q) => ({
        text: q.text.trim(),
        points: q.points,
        options: q.options.map((o) => ({ text: o.text.trim(), correct: o.correct })),
      }));
    }
    setBusy(true);
    try {
      if (a) await api(`/assessments/${a.id}`, { method: "PATCH", body });
      else await api(`/units/${unitId}/assessments`, { method: "POST", body: { ...body, type } });
      toast.success(a ? tr("Kazi imehifadhiwa.", "Assessment saved.") : tr("Kazi imeongezwa.", "Assessment added."));
      onSaved();
      onOpenChange(false);
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="max-h-[92vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{a ? tr(`Hariri: ${ASSESSMENT[a.type]}`, `Edit: ${ASSESSMENT[a.type]}`) : tr("Ongeza kazi", "Add assessment")}</DialogTitle>
          <DialogDescription>
            {a && a.submission_count > 0
              ? tr(
                  `Wanafunzi ${a.submission_count} wameshawasilisha. Alama zao zinabaki; mabadiliko yatatumika kwa mawasilisho mapya.`,
                  `${a.submission_count} ${a.submission_count === 1 ? "learner has" : "learners have"} already submitted. Their grades stay; changes apply to new submissions.`,
                )
              : typeHelp(type)}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={save} onInput={clearOnInput(setErrors)} className="space-y-5" noValidate>
          {!a && (
            <div role="group" aria-label={tr("Aina ya kazi", "Assessment type")} className="grid gap-2 sm:grid-cols-3">
              {(Object.keys(ASSESSMENT) as AssessmentType[]).map((t) => (
                <button
                  key={t}
                  type="button"
                  aria-pressed={type === t}
                  onClick={() => setType(t)}
                  className={cn(
                    "rounded-xl border-2 px-3 py-2.5 text-left font-semibold",
                    type === t ? "border-primary bg-anga" : "border-border hover:border-input",
                  )}
                >
                  {ASSESSMENT[t]}
                </button>
              ))}
            </div>
          )}
          <div>
            <Label htmlFor="a-title">{tr("Jina la kazi", "Assessment name")}</Label>
            <Input id="a-title" data-field="title" aria-invalid={!!errors.title} aria-describedby="a-title-error" className="mt-1.5 h-11" value={title} onChange={(e) => setTitle(e.target.value)}  />
<FieldError id="a-title-error" message={errors.title} />
          </div>
          <div>
            <Label htmlFor="a-inst">{tr("Maelekezo kwa mwanafunzi", "Instructions for the learner")}</Label>
            <Textarea id="a-inst" rows={3} className="mt-1.5" value={instructions} onChange={(e) => setInstructions(e.target.value)} />
          </div>

          <div className="space-y-3 rounded-xl bg-muted p-4">
            <label className="flex items-center justify-between gap-4">
              <span>
                <span className="block font-medium">{tr("Ya lazima", "Required")}</span>
                <span className="block text-sm text-muted-foreground">{tr("Mwanafunzi hawezi kukamilisha sehemu bila kuifanya.", "The learner cannot complete the unit without doing it.")}</span>
              </span>
              <Switch checked={required} onCheckedChange={setRequired} />
            </label>
            {type !== "exercise" && (
              <label className="flex items-center justify-between gap-4">
                <span>
                  <span className="block font-medium">{tr("Inapewa alama", "Graded")}</span>
                  <span className="block text-sm text-muted-foreground">{tr("Alama inaingia kwenye alama ya kozi.", "The grade counts towards the course grade.")}</span>
                </span>
                <Switch checked={graded} onCheckedChange={setGraded} />
              </label>
            )}
            {type === "practical" && !graded && (
              <label className="flex items-center justify-between gap-4">
                <span>
                  <span className="block font-medium">{tr("Inahitaji mapitio yako", "Needs your review")}</span>
                  <span className="block text-sm text-muted-foreground">{tr("Ukizima, kazi inahifadhiwa tu kwenye kazi za mwanafunzi.", "If you turn this off, the work is simply saved to the learner's portfolio.")}</span>
                </span>
                <Switch checked={review} onCheckedChange={setReview} />
              </label>
            )}
          </div>

          {type !== "exercise" && (
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <Label htmlFor="a-pass">{tr("Alama ya kufaulu (%)", "Pass mark (%)")}</Label>
                <Input id="a-pass" data-field="pass_mark" aria-invalid={!!errors.pass_mark} aria-describedby="a-pass-error" type="number" min={0} max={100} className="mt-1.5 h-11" placeholder={tr("Hakuna", "None")} value={passMark} disabled={!graded} onChange={(e) => setPassMark(e.target.value)} />
<FieldError id="a-pass-error" message={errors.pass_mark} />
              </div>
              <div>
                <Label htmlFor="a-max">{tr("Idadi ya majaribio", "Number of attempts")}</Label>
                <Input id="a-max" data-field="max_attempts" aria-invalid={!!errors.max_attempts} aria-describedby="a-max-error" type="number" min={1} className="mt-1.5 h-11" placeholder={tr("Bila kikomo", "Unlimited")} value={maxAttempts} onChange={(e) => setMaxAttempts(e.target.value)} />
<FieldError id="a-max-error" message={errors.max_attempts} />
              </div>
              <div>
                <Label htmlFor="a-deadline">{tr("Mwisho wa kuwasilisha", "Submission deadline")}</Label>
                <Input id="a-deadline" type="datetime-local" className="mt-1.5 h-11" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
              </div>
            </div>
          )}

          {type === "mcq" && (
            <div className="space-y-4">
              <p className="font-heading text-lg font-bold text-usiku">{tr("Maswali", "Questions")}</p>
              {questions.map((q, i) => (
                <fieldset key={i} className="rounded-xl border p-4">
                  <legend className="sr-only">{tr(`Swali la ${i + 1}`, `Question ${i + 1}`)}</legend>
                  <div className="flex items-start gap-3">
                    <span className="mt-2.5 font-heading font-bold text-muted-foreground">{i + 1}.</span>
                    <Textarea
                      rows={2}
                      aria-label={tr(`Maandishi ya swali la ${i + 1}`, `Text of question ${i + 1}`)}
                      placeholder={tr("Andika swali", "Write the question")}
                      value={q.text}
                      onChange={(e) => patchQ(i, { text: e.target.value })}
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-lg"
                      aria-label={tr(`Futa swali la ${i + 1}`, `Delete question ${i + 1}`)}
                      disabled={questions.length === 1}
                      onClick={() => setQuestions(questions.filter((_, n) => n !== i))}
                    >
                      <Trash2 />
                    </Button>
                  </div>
                  <p className="mt-3 ml-7 text-sm text-muted-foreground">{tr("Weka tiki kwenye kila jibu sahihi.", "Tick every correct answer.")}</p>
                  <ul className="mt-2 ml-7 space-y-2">
                    {q.options.map((o, j) => (
                      <li key={j} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={o.correct}
                          aria-label={tr(`Chaguo la ${j + 1} ni sahihi`, `Option ${j + 1} is correct`)}
                          onChange={(e) => patchO(i, j, { correct: e.target.checked })}
                          className="size-5 shrink-0 accent-[var(--success)]"
                        />
                        <Input
                          className={cn("h-10", o.correct && "border-success/60 bg-success/5")}
                          aria-label={tr(`Maandishi ya chaguo la ${j + 1}`, `Text of option ${j + 1}`)}
                          placeholder={tr(`Chaguo la ${j + 1}`, `Option ${j + 1}`)}
                          value={o.text}
                          onChange={(e) => patchO(i, j, { text: e.target.value })}
                        />
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon-lg"
                          aria-label={tr(`Ondoa chaguo la ${j + 1}`, `Remove option ${j + 1}`)}
                          disabled={q.options.length <= 2}
                          onClick={() => patchQ(i, { options: q.options.filter((_, n) => n !== j) })}
                        >
                          <Trash2 />
                        </Button>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-3 ml-7 flex flex-wrap items-center gap-4">
                    <Button
                      type="button"
                      variant="outline"
                      size="lg"
                      disabled={q.options.length >= 10}
                      onClick={() => patchQ(i, { options: [...q.options, { text: "", correct: false }] })}
                    >
                      <Plus /> {tr("Chaguo jingine", "Another option")}
                    </Button>
                    <label className="flex items-center gap-2 text-sm">
                      {tr("Pointi", "Points")}
                      <Input
                        type="number"
                        min={1}
                        className="h-9 w-20"
                        value={q.points}
                        onChange={(e) => patchQ(i, { points: Math.max(1, Number(e.target.value) || 1) })}
                      />
                    </label>
                  </div>
                </fieldset>
              ))}
              <Button type="button" variant="outline" className="h-11 px-4" onClick={() => setQuestions([...questions, blankQuestion()])}>
                <Plus /> {tr("Swali jingine", "Another question")}
              </Button>
            </div>
          )}

          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              {busy ? tr("Inahifadhi...", "Saving...") : a ? tr("Hifadhi kazi", "Save assessment") : tr("Ongeza kazi", "Add assessment")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
