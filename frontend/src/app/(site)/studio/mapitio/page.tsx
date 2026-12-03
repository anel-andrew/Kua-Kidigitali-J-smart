"use client";

import { useState } from "react";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Link2 } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { SUBMISSION, ago, date, errorText, percent } from "@/lib/sw";
import type { Paged, ReviewRequest, Submission, SubmissionDetail, VersionSummary } from "@/lib/types";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { FileLink } from "@/components/file-link";
import { Empty, ErrorState, FieldError, Page, PageHeader } from "@/components/states";
import { Segmented } from "@/components/segmented";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";

// Both languages are stored; the label is picked with tr() at render time.
const TABS: { value: string; label: [string, string] }[] = [
  { value: "awaiting_review", label: ["Zinasubiri mapitio", "Awaiting review"] },
  { value: "revision_requested", label: ["Zimerudishwa", "Returned"] },
  { value: "graded", label: ["Zimepewa alama", "Graded"] },
];

function ReviewForm({ detail, onDone }: { detail: SubmissionDetail; onDone: () => void }) {
  const { submission: s, assessment: a, review } = detail;
  const [score, setScore] = useState(review?.score_percent?.toString() ?? s.score_percent?.toString() ?? "");
  const [feedback, setFeedback] = useState(review?.feedback ?? s.feedback ?? "");
  const [busy, setBusy] = useState<ReviewRequest["action"] | null>(null);
  const [error, setError] = useState<string>();
  const locked = s.status === "revision_requested";

  async function send(action: ReviewRequest["action"]) {
    setError(undefined);
    const value = score === "" ? null : Number(score);
    if (action === "publish" && a.graded && (value === null || value < 0 || value > 100)) {
      setError(tr("Weka alama kati ya 0 na 100.", "Enter a score between 0 and 100."));
      return;
    }
    if (action === "request_revision" && !feedback.trim()) {
      setError(
        tr(
          "Andika mrejesho unaomweleza mwanafunzi cha kurekebisha.",
          "Write feedback that tells the learner what to fix.",
        ),
      );
      return;
    }
    setBusy(action);
    try {
      await api<Submission>(`/submissions/${s.id}/review`, {
        method: "PATCH",
        body: { action, feedback: feedback.trim() || null, score_percent: a.graded ? value : null },
      });
      toast.success(
        action === "draft"
          ? tr("Rasimu imehifadhiwa. Mwanafunzi haioni bado.", "Draft saved. The learner cannot see it yet.")
          : action === "publish"
            ? tr("Mapitio yamechapishwa. Mwanafunzi amearifiwa.", "Review published. The learner has been notified.")
            : tr("Kazi imerudishwa kwa mwanafunzi airekebishe.", "The work has been returned to the learner to revise."),
      );
      onDone();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-5">
      {a.instructions && (
        <div className="rounded-xl bg-muted p-4 text-sm">
          <p className="font-semibold">{tr("Maelekezo ya kazi", "Task instructions")}</p>
          <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{a.instructions}</p>
        </div>
      )}
      <div>
        <p className="text-sm font-semibold">{tr("Alichowasilisha mwanafunzi", "What the learner submitted")}</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {s.file_ids.map((f, i) => (
            <FileLink key={f} fileId={f} label={tr(`Faili ${i + 1}`, `File ${i + 1}`)} />
          ))}
          {s.links.map((l) => (
            <a
              key={l}
              href={l}
              target="_blank"
              rel="noreferrer"
              className="inline-flex max-w-full items-center gap-1.5 rounded-full border px-3 py-1 text-sm hover:border-primary hover:text-primary"
            >
              <Link2 className="size-3.5 shrink-0" /> <span className="truncate">{l.replace(/^https:\/\//, "")}</span>
            </a>
          ))}
        </div>
      </div>
      {locked ? (
        <p className="rounded-xl bg-muted px-4 py-3 text-sm">
          {tr(
            "Kazi hii imerudishwa kwa mwanafunzi. Utaipitia tena akiwasilisha upya.",
            "This work has been returned to the learner. You will review it again when they resubmit.",
          )}
        </p>
      ) : (
        <>
          {a.graded && (
            <div className="max-w-40">
              <Label htmlFor="score">{tr("Alama (0 hadi 100)", "Score (0 to 100)")}</Label>
              <Input id="score" type="number" min={0} max={100} className="mt-1.5 h-11" value={score} onChange={(e) => setScore(e.target.value)} />
            </div>
          )}
          <div>
            <Label htmlFor="feedback">{tr("Mrejesho kwa mwanafunzi", "Feedback for the learner")}</Label>
            <Textarea id="feedback" rows={5} className="mt-1.5" value={feedback} onChange={(e) => setFeedback(e.target.value)} />
          </div>
          <FieldError message={error} />
          <div className="flex flex-wrap gap-2">
            <Button className="h-11 px-5" loading={busy === "publish"} disabled={!!busy} onClick={() => send("publish")}>
              {busy === "publish" ? tr("Inachapisha...", "Publishing...") : tr("Chapisha mapitio", "Publish review")}
            </Button>
            <Button variant="outline" className="h-11 px-4" loading={busy === "request_revision"} disabled={!!busy} onClick={() => send("request_revision")}>
              {tr("Omba marekebisho", "Request revision")}
            </Button>
            <Button variant="ghost" className="h-11 px-4" loading={busy === "draft"} disabled={!!busy} onClick={() => send("draft")}>
              {tr("Hifadhi rasimu", "Save draft")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

export default function ReviewQueuePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("awaiting_review");
  const [openId, setOpenId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState("all");
  const courses = useApi<Paged<VersionSummary>>("/staff/courses", { page_size: 100 });
  const queue = useApi<Paged<Submission>>("/review-queue", {
    status,
    version_id: versionId === "all" ? undefined : versionId,
    page_size: 50,
  });
  const items = queue.data?.items ?? [];
  const details = useQueries({
    queries: items.map((s) => ({
      queryKey: [`/submissions/${s.id}`, null, user?.id ?? null],
      queryFn: () => api<SubmissionDetail>(`/submissions/${s.id}`),
    })),
  });
  const openQuery = openId ? details[items.findIndex((s) => s.id === openId)] : undefined;
  const open = openQuery?.data;

  return (
    <Page>
      <PageHeader
        title={tr("Mapitio", "Reviews")}
        lead={tr(
          "Kazi za vitendo za wanafunzi wa kozi zako. Za zamani zaidi zinaanza.",
          "Practical work from the learners on your courses. The oldest come first.",
        )}
      />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Segmented
          label={tr("Chuja kwa hali", "Filter by status")}
          value={status}
          onChange={setStatus}
          options={TABS.map((t) => ({ value: t.value, label: tr(t.label[0], t.label[1]) }))}
        />
        <Select value={versionId} onValueChange={setVersionId}>
          <SelectTrigger className="h-10 w-72 max-w-full bg-white" aria-label={tr("Chuja kwa kozi", "Filter by course")}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{tr("Kozi zote", "All courses")}</SelectItem>
            {courses.data?.items.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                {c.title ?? tr("Kozi bila jina", "Untitled course")}
                {c.version_number > 1 ? tr(` (toleo la ${c.version_number})`, ` (edition ${c.version_number})`) : ""}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {queue.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : queue.isError ? (
        <ErrorState error={queue.error} retry={() => queue.refetch()} />
      ) : items.length === 0 ? (
        <Empty
          title={
            status === "awaiting_review"
              ? tr("Hakuna kazi inayosubiri mapitio", "No work is awaiting review")
              : tr("Hakuna kazi katika hali hii", "No work with this status")
          }
          hint={
            status === "awaiting_review"
              ? tr(
                  "Mwanafunzi akiwasilisha kazi ya vitendo utaiona hapa na kupata arifa.",
                  "When a learner submits practical work you will see it here and get a notification.",
                )
              : undefined
          }
        />
      ) : (
        <ul className="divide-y rounded-2xl border bg-white">
          {items.map((s, i) => {
            const d = details[i]?.data;
            return (
              <li key={s.id}>
                <button onClick={() => setOpenId(s.id)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 p-4 text-left hover:bg-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold">{d?.assessment.title ?? tr("Kazi ya vitendo", "Practical work")}</span>
                    <span className="block text-sm text-muted-foreground">
                      {tr(`Uwasilishaji wa ${s.attempt}, ${ago(s.submitted_at)}`, `Submission ${s.attempt}, ${ago(s.submitted_at)}`)}
                      {d?.review?.state === "draft" ? tr(", una rasimu", ", you have a draft") : ""}
                    </span>
                  </span>
                  {s.score_percent !== null && <span className="font-heading font-bold text-usiku">{percent(s.score_percent)}</span>}
                  <span className="text-sm font-medium text-primary">
                    {s.status === "awaiting_review" ? tr("Pitia", "Review") : SUBMISSION[s.status]}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <Dialog open={!!openId} onOpenChange={(o) => !o && setOpenId(null)}>
        <DialogContent onInteractOutside={(e) => e.preventDefault()} className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
          <DialogHeader>
            <DialogTitle className="font-heading text-xl text-usiku">{open?.assessment.title ?? tr("Kazi ya vitendo", "Practical work")}</DialogTitle>
            <DialogDescription>
              {open
                ? tr(`Iliwasilishwa ${date(open.submission.submitted_at, true)}`, `Submitted ${date(open.submission.submitted_at, true)}`)
                : tr("Inapakia...", "Loading...")}
            </DialogDescription>
          </DialogHeader>
          {open ? (
            <ReviewForm
              key={open.submission.id}
              detail={open}
              onDone={() => {
                setOpenId(null);
                queryClient.invalidateQueries();
              }}
            />
          ) : (
            openQuery?.isError ? (
            <ErrorState error={openQuery.error} retry={() => openQuery.refetch()} />
          ) : (
            <Skeleton className="h-40 w-full" />
          )
          )}
        </DialogContent>
      </Dialog>
    </Page>
  );
}
