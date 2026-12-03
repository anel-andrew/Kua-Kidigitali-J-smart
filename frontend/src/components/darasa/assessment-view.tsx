"use client";

import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CalendarClock, Check, CircleCheck, CircleX, FileUp, Link2, RotateCcw, Trash2 } from "@/components/icons";
import { api, idempotencyKey, upload as uploadFile } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useUnsavedWarning } from "@/lib/use-unsaved";
import { tr } from "@/lib/i18n";
import { ASSESSMENT, SUBMISSION, date, errorText, percent } from "@/lib/sw";
import type { ExerciseCompletion, FileRecord, LearnerAssessment, Paged, Submission } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";

function Facts({ a }: { a: LearnerAssessment }) {
  const facts: string[] = [a.required ? tr("Ya lazima", "Required") : tr("Si ya lazima", "Optional")];
  if (a.pass_mark !== null) facts.push(tr(`Alama ya kufaulu ${percent(a.pass_mark)}`, `Pass mark ${percent(a.pass_mark)}`));
  if (a.max_attempts !== null) facts.push(
      tr(
        `Majaribio yaliyobaki ${a.attempts_remaining ?? 0} kati ya ${a.max_attempts}`,
        `${a.attempts_remaining ?? 0} of ${a.max_attempts} ${a.max_attempts === 1 ? "attempt" : "attempts"} left`,
      ),
    );
  if (a.best_score_percent !== null) facts.push(tr(`Alama yako bora ${percent(a.best_score_percent)}`, `Your best score ${percent(a.best_score_percent)}`));
  return (
    <ul className="mt-4 flex flex-wrap gap-2">
      {facts.map((f) => (
        <li key={f}>
          <Badge variant="outline" className="h-7 px-3 text-sm font-normal">
            {f}
          </Badge>
        </li>
      ))}
      {a.deadline && (
        <li>
          <Badge variant="outline" className="h-7 gap-1.5 px-3 text-sm font-normal">
            <CalendarClock className="size-3.5" /> {tr("Mwisho", "Due")} {date(a.deadline, true)}
          </Badge>
        </li>
      )}
    </ul>
  );
}

function Mcq({ a, onDone }: { a: LearnerAssessment; onDone: () => void }) {
  const [picked, setPicked] = useState<Record<string, string[]>>({});
  const [result, setResult] = useState<Submission | null>(null);
  const [busy, setBusy] = useState(false);
  // The key stays the same across retries of one attempt, so a dropped connection never burns two attempts.
  const key = useRef(idempotencyKey());
  const answered = a.questions.filter((q) => (picked[q.id] ?? []).length > 0).length;
  const unanswered = a.questions.length - answered;
  const lastAttempt = a.attempts_remaining === 1;
  const [confirming, setConfirming] = useState(false);
  useUnsavedWarning(answered > 0 && !result);

  function toggle(qid: string, oid: string, single: boolean) {
    setPicked((p) => {
      const current = p[qid] ?? [];
      const next = single ? [oid] : current.includes(oid) ? current.filter((o) => o !== oid) : [...current, oid];
      return { ...p, [qid]: next };
    });
  }

  async function submit() {
    setBusy(true);
    try {
      const submission = await api<Submission>(`/assessments/${a.id}/submissions`, {
        method: "POST",
        headers: { "Idempotency-Key": key.current },
        body: {
          revision_id: a.revision_id,
          answers: a.questions.map((q) => ({ question_id: q.id, option_ids: picked[q.id] ?? [] })),
        },
      });
      key.current = idempotencyKey();
      setResult(submission);
      onDone();
    } catch (e) {
      toast.error(errorText(e));
      onDone();
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    const passed = a.pass_mark === null || (result.score_percent ?? 0) >= a.pass_mark;
    return (
      <div
        role="status"
        tabIndex={-1}
        ref={(node) => node?.focus()}
        className={cn(
          "mt-8 rounded-2xl border-2 p-6",
          passed ? "border-success/40 bg-success/5" : "border-warning/40 bg-warning/5",
        )}
      >
        <div className="flex items-center gap-3">
          {passed ? <CircleCheck className="size-8 text-success" /> : <CircleX className="size-8 text-warning" />}
          <div>
            <p className="font-heading text-3xl font-extrabold text-usiku">{percent(result.score_percent)}</p>
            <p className="text-sm font-medium">
              {a.pass_mark === null
                ? tr("Majibu yako yamepokelewa.", "Your answers have been received.")
                : passed
                  ? tr("Umefaulu jaribio hili.", "You passed this quiz.")
                  : tr(
                    `Hujafikia alama ya kufaulu ya ${percent(a.pass_mark)}.`,
                    `You did not reach the pass mark of ${percent(a.pass_mark)}.`,
                  )}
            </p>
          </div>
        </div>
        {a.can_submit && (result.score_percent ?? 0) < 100 && (
          <Button
            variant="outline"
            size="lg"
            className="mt-5"
            onClick={() => {
              setResult(null);
              setPicked({});
            }}
          >
            <RotateCcw /> {passed ? tr("Jaribu tena kuboresha alama", "Try again to improve your score") : tr("Jaribu tena", "Try again")}
          </Button>
        )}
        {a.can_submit && (result.score_percent ?? 0) < 100 && (
          <p className="mt-2 text-sm text-muted-foreground">{tr("Alama yako bora ndiyo inayohesabiwa.", "Your best score is the one that counts.")}</p>
        )}
      </div>
    );
  }

  if (!a.can_submit) {
    return (
      <p className="mt-8 rounded-xl bg-muted px-4 py-3 text-sm">
        {a.attempts_remaining === 0
          ? tr("Umetumia majaribio yote. Alama yako bora imehifadhiwa.", "You have used all your attempts. Your best score has been saved.")
          : tr("Jaribio hili halipokei majibu kwa sasa.", "This quiz is not accepting answers right now.")}
      </p>
    );
  }

  return (
    <form
      className="mt-8 space-y-8"
      onSubmit={(e) => {
        e.preventDefault();
        // A graded attempt cannot be taken back, so pause when questions are blank or it is the last try.
        if (unanswered > 0 || lastAttempt) setConfirming(true);
        else submit();
      }}
    >
      <Dialog open={confirming} onOpenChange={setConfirming}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-heading text-xl text-usiku">{tr("Wasilisha majibu sasa?", "Submit your answers now?")}</DialogTitle>
            <DialogDescription>
              {[
                unanswered > 0
                  ? tr(
                      `Hujajibu maswali ${unanswered}. Yatahesabiwa kama makosa.`,
                      unanswered === 1 ? "You left 1 question blank. It will be marked wrong." : `You left ${unanswered} questions blank. They will be marked wrong.`,
                    )
                  : "",
                lastAttempt ? tr("Hili ni jaribio lako la mwisho.", "This is your last attempt.") : "",
              ]
                .filter(Boolean)
                .join(" ")}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="ghost" className="h-10 px-4" onClick={() => setConfirming(false)}>
              {tr("Rudi kwenye maswali", "Back to the questions")}
            </Button>
            <Button
              type="button"
              className="h-10 px-4"
              onClick={() => {
                setConfirming(false);
                submit();
              }}
            >
              {tr("Wasilisha majibu", "Submit answers")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {a.questions.map((q, i) => {
        const single = q.selection_mode === "single";
        return (
          <fieldset key={q.id}>
            <legend className="text-lg font-semibold">
              <span className="mr-2 text-muted-foreground">{i + 1}.</span>
              {q.text}
            </legend>
            <p className="mt-1 text-sm text-muted-foreground">
              {single ? tr("Chagua jibu moja.", "Choose one answer.") : tr("Chagua majibu yote yaliyo sahihi.", "Choose all the correct answers.")}
            </p>
            <div className="mt-3 space-y-2">
              {q.options.map((o) => {
                const on = (picked[q.id] ?? []).includes(o.id);
                return (
                  <label
                    key={o.id}
                    className={cn(
                      "flex cursor-pointer items-center gap-3 rounded-xl border-2 px-4 py-3 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring has-[:focus-visible]:ring-offset-2",
                      on ? "border-primary bg-anga" : "border-border hover:border-input",
                    )}
                  >
                    <input
                      type={single ? "radio" : "checkbox"}
                      name={q.id}
                      checked={on}
                      onChange={() => toggle(q.id, o.id, single)}
                      className="sr-only"
                    />
                    <span
                      aria-hidden
                      className={cn(
                        "grid size-5 shrink-0 place-items-center border-2",
                        single ? "rounded-full" : "rounded-md",
                        on ? "border-primary bg-primary text-white" : "border-input",
                      )}
                    >
                      {on && <Check className="size-3.5" strokeWidth={3} />}
                    </span>
                    {o.text}
                  </label>
                );
              })}
            </div>
          </fieldset>
        );
      })}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" className="h-12 rounded-xl px-6 text-base" loading={busy} disabled={busy || answered === 0}>
          {busy ? tr("Inawasilisha...", "Submitting...") : tr("Wasilisha majibu", "Submit answers")}
        </Button>
        <span className="text-sm text-muted-foreground">
          {tr(`Umejibu ${answered} kati ya ${a.questions.length}`, `Answered ${answered} of ${a.questions.length}`)}
        </span>
      </div>
    </form>
  );
}

function Practical({ a, onDone }: { a: LearnerAssessment; onDone: () => void }) {
  const history = useApi<Paged<Submission>>(`/assessments/${a.id}/submissions`, { page_size: 20 });
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [links, setLinks] = useState<string[]>([]);
  const [link, setLink] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<{ name: string; percent: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(idempotencyKey());
  const input = useRef<HTMLInputElement>(null);
  const latest = history.data?.items.slice().sort((x, y) => y.attempt - x.attempt)[0];
  useUnsavedWarning(files.length > 0 || links.length > 0);

  async function upload(list: FileList | null) {
    if (!list?.length) return;
    setUploading(true);
    for (const file of Array.from(list)) {
      if (a.max_file_bytes && file.size > a.max_file_bytes) {
        toast.error(tr(`${file.name}: faili ni kubwa mno.`, `${file.name}: the file is too large.`));
        continue;
      }
      const form = new FormData();
      form.append("file", file);
      form.append("purpose", "submission");
      try {
        setProgress({ name: file.name, percent: 0 });
        const record = await uploadFile<FileRecord>(form, (percent) => setProgress({ name: file.name, percent }));
        setFiles((f) => [...f, record]);
      } catch (e) {
        toast.error(`${file.name}: ${errorText(e)}`);
      }
    }
    setUploading(false);
    setProgress(null);
    if (input.current) input.current.value = "";
  }

  function addLink() {
    const value = link.trim();
    if (!/^https:\/\/\S+\.\S+/.test(value)) {
      toast.error(tr("Kiungo kianze na https://", "The link must start with https://"));
      return;
    }
    setLinks((l) => [...l, value]);
    setLink("");
  }

  async function submit() {
    setBusy(true);
    try {
      await api<Submission>(`/assessments/${a.id}/submissions`, {
        method: "POST",
        headers: { "Idempotency-Key": key.current },
        body: { revision_id: a.revision_id, file_ids: files.map((f) => f.id), links },
      });
      key.current = idempotencyKey();
      setFiles([]);
      setLinks([]);
      toast.success(
        a.review_required
          ? tr("Kazi imewasilishwa. Mkufunzi ataipitia.", "Work submitted. A tutor will review it.")
          : tr("Kazi imehifadhiwa.", "Work saved."),
      );
      history.refetch();
      onDone();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 space-y-6">
      {history.isError && <ErrorState error={history.error} />}
      {latest && (
        <div
          className={cn(
            "rounded-2xl border-2 p-5",
            latest.status === "revision_requested" ? "border-warning/40 bg-warning/5" : "border-border bg-muted/50",
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold">
              {tr(`Uwasilishaji wa ${latest.attempt}`, `Submission ${latest.attempt}`)}: {SUBMISSION[latest.status]}
            </p>
            {latest.score_percent !== null && (
              <p className="font-heading text-2xl font-extrabold text-usiku">{percent(latest.score_percent)}</p>
            )}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {tr("Uliwasilisha", "Submitted")} {date(latest.submitted_at, true)}
          </p>
          {latest.feedback && (
            <blockquote className="mt-3 border-l-4 border-primary bg-white px-4 py-3 text-sm">
              <span className="block font-semibold">{tr("Mrejesho wa mkufunzi", "Tutor feedback")}</span>
              <span className="whitespace-pre-wrap">{latest.feedback}</span>
            </blockquote>
          )}
        </div>
      )}

      {a.can_submit ? (
        <div className="rounded-2xl border p-5">
          <p className="font-semibold">{latest ? tr("Wasilisha tena", "Submit again") : tr("Wasilisha kazi yako", "Submit your work")}</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {tr(
              `Pakia picha au PDF${a.max_file_bytes ? ` (hadi MB ${Math.round(a.max_file_bytes / 1048576)})` : ""}, au weka kiungo cha kazi yako.`,
              `Upload a photo or PDF${a.max_file_bytes ? ` (up to ${Math.round(a.max_file_bytes / 1048576)} MB)` : ""}, or add a link to your work.`,
            )}
          </p>
          <input
            ref={input}
            type="file"
            multiple
            accept={a.allowed_mime_types.join(",")}
            className="peer sr-only"
            disabled={uploading}
            id={`up-${a.id}`}
            onChange={(e) => upload(e.target.files)}
          />
          <label
            htmlFor={`up-${a.id}`}
            className="mt-4 flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-input px-4 py-8 text-center peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2 peer-disabled:cursor-wait peer-disabled:opacity-60 hover:border-primary hover:bg-anga"
          >
            <FileUp className="size-6 text-primary" />
            <span className="font-medium">{uploading ? tr("Inapakia...", "Uploading...") : tr("Chagua faili kutoka kwenye simu au kompyuta", "Choose files from your phone or computer")}</span>
          </label>
          {progress && (
            <div className="mt-3" role="status">
              <div className="flex justify-between gap-3 text-sm">
                <span className="truncate">{progress.name}</span>
                <span className="font-semibold">{progress.percent}%</span>
              </div>
              <Progress value={progress.percent} className="mt-1 h-1.5" aria-label={tr("Maendeleo ya kupakia", "Upload progress")} />
            </div>
          )}
          {(files.length > 0 || links.length > 0) && (
            <ul className="mt-3 space-y-2">
              {files.map((f) => (
                <li key={f.id} className="flex items-center justify-between gap-3 rounded-lg bg-muted px-3 py-2 text-sm">
                  <span className="truncate">{f.name}</span>
                  <button className="-m-2 p-2" aria-label={tr(`Ondoa ${f.name}`, `Remove ${f.name}`)} onClick={() => setFiles((x) => x.filter((y) => y.id !== f.id))}>
                    <Trash2 className="size-4 text-muted-foreground hover:text-destructive" />
                  </button>
                </li>
              ))}
              {links.map((l) => (
                <li key={l} className="flex items-center justify-between gap-3 rounded-lg bg-muted px-3 py-2 text-sm">
                  <span className="flex min-w-0 items-center gap-2">
                    <Link2 className="size-4 shrink-0" /> <span className="truncate">{l}</span>
                  </span>
                  <button aria-label={tr("Ondoa kiungo", "Remove link")} onClick={() => setLinks((x) => x.filter((y) => y !== l))}>
                    <Trash2 className="size-4 text-muted-foreground hover:text-destructive" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-4 flex gap-2">
            <label htmlFor={`link-${a.id}`} className="sr-only">
              {tr("Kiungo cha kazi yako", "Link to your work")}
            </label>
            <Input
              id={`link-${a.id}`}
              className="h-11"
              placeholder="https://"
              value={link}
              onChange={(e) => setLink(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addLink();
                }
              }}
            />
            <Button type="button" variant="outline" className="h-11" onClick={addLink} disabled={!link.trim()}>
              {tr("Ongeza kiungo", "Add link")}
            </Button>
          </div>
          <Button
            className="mt-5 h-12 rounded-xl px-6 text-base"
            loading={busy}
            disabled={busy || uploading || (files.length === 0 && links.length === 0)}
            onClick={submit}
          >
            {busy ? tr("Inawasilisha...", "Submitting...") : tr("Wasilisha kazi", "Submit work")}
          </Button>
        </div>
      ) : (
        !latest && <p className="rounded-xl bg-muted px-4 py-3 text-sm">{tr("Kazi hii haipokei mawasilisho kwa sasa.", "This task is not accepting submissions right now.")}</p>
      )}
    </div>
  );
}

function Exercise({ a, onDone }: { a: LearnerAssessment; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  if (a.requirement_met || a.attempts_used > 0) {
    return (
      <p className="mt-8 flex items-center gap-2 font-semibold text-success">
        <CircleCheck className="size-5" /> {tr("Umemaliza zoezi hili", "You have finished this exercise")}
      </p>
    );
  }
  return (
    <Button
      className="mt-8 h-12 rounded-xl px-6 text-base"
      loading={busy}
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await api<ExerciseCompletion>(`/assessments/${a.id}/complete`, { method: "POST" });
          toast.success(tr("Zoezi limekamilika.", "Exercise completed."));
          onDone();
        } catch (e) {
          toast.error(errorText(e));
        } finally {
          setBusy(false);
        }
      }}
    >
      <Check /> {tr("Nimemaliza zoezi", "I have finished the exercise")}
    </Button>
  );
}

export function AssessmentView({ assessment: a }: { assessment: LearnerAssessment }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries();
  return (
    <article>
      <p className="text-sm font-medium text-primary">{ASSESSMENT[a.type]}</p>
      <h1 className="mt-1 text-3xl font-extrabold text-usiku sm:text-4xl">{a.title}</h1>
      <Facts a={a} />
      {a.instructions && <div className="somo mt-6 text-[1.0625rem]">{a.instructions}</div>}
      {a.type === "mcq" && <Mcq key={a.revision_id} a={a} onDone={refresh} />}
      {a.type === "practical" && <Practical a={a} onDone={refresh} />}
      {a.type === "exercise" && <Exercise a={a} onDone={refresh} />}
    </article>
  );
}
