"use client";

import { useState } from "react";
import { useQueries } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, Lock, Send } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { SUBMISSION, date, errorText, percent } from "@/lib/sw";
import type { Assessment, LearnerDetail, Paged, RosterEntry } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Empty, ErrorState, FieldError } from "@/components/states";
import { clearOnInput, focusFirstInvalid, problems, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";

const PAGE_SIZE = 50;

function LearnerRecord({ versionId, learnerId, onClose }: { versionId: string; learnerId: string; onClose: () => void }) {
  const { user } = useAuth();
  const detail = useApi<LearnerDetail>(`/versions/${versionId}/learners/${learnerId}`);
  const units = detail.data?.units ?? [];
  // Submissions carry only the assessment ID; the titles come from each unit's assessments.
  const assessments = useQueries({
    queries: units.map((u) => ({
      queryKey: [`/units/${u.id}/assessments`, null, user?.id ?? null],
      queryFn: () => api<Assessment[]>(`/units/${u.id}/assessments`),
    })),
  });
  const titles = new Map(assessments.flatMap((q) => q.data ?? []).map((a) => [a.id, a.title]));
  const d = detail.data;

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{d?.user.name ?? tr("Mwanafunzi", "Learner")}</DialogTitle>
          <DialogDescription>
            {d
              ? tr(
                  `${d.user.email}. Alijiunga ${date(d.enrollment.enrolled_at)}.`,
                  `${d.user.email}. Enrolled ${date(d.enrollment.enrolled_at)}.`,
                )
              : tr("Inapakia...", "Loading...")}
          </DialogDescription>
        </DialogHeader>
        {detail.isError ? (
          <ErrorState error={detail.error} retry={() => detail.refetch()} />
        ) : !d ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-muted p-3">
                <p className="text-sm text-muted-foreground">{tr("Maendeleo", "Progress")}</p>
                <p className="font-heading text-2xl font-extrabold text-usiku">{Math.round(d.enrollment.progress_percent)}%</p>
              </div>
              <div className="rounded-xl bg-muted p-3">
                <p className="text-sm text-muted-foreground">{tr("Alama ya kozi", "Course grade")}</p>
                <p className="font-heading text-2xl font-extrabold text-usiku">{percent(d.enrollment.grade_percent)}</p>
              </div>
            </div>
            <div>
              <p className="font-semibold">{tr("Sehemu", "Units")}</p>
              <ol className="mt-2 space-y-1.5">
                {d.units.map((u, i) => (
                  <li key={u.id} className="flex items-center gap-3 text-sm">
                    <span
                      className={cn(
                        "grid size-6 shrink-0 place-items-center rounded-full border text-xs font-bold",
                        u.completed ? "border-success bg-success text-white" : "border-input text-muted-foreground",
                      )}
                    >
                      {u.completed ? <Check className="size-3.5" strokeWidth={3} /> : u.locked ? <Lock className="size-3" /> : i + 1}
                    </span>
                    <span className="flex-1">{u.title}</span>
                    <span className="text-muted-foreground">
                      {u.completed ? tr("Imekamilika", "Completed") : u.locked ? tr("Imefungwa", "Locked") : tr("Inaendelea", "In progress")}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
            <div>
              <p className="font-semibold">{tr("Mawasilisho", "Submissions")}</p>
              {d.submissions.length === 0 ? (
                <p className="mt-2 text-sm text-muted-foreground">{tr("Hajawasilisha kazi yoyote bado.", "No work submitted yet.")}</p>
              ) : (
                <ul className="mt-2 divide-y rounded-xl border">
                  {d.submissions.map((s) => (
                    <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-sm">
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">{titles.get(s.assessment_id) ?? tr("Kazi", "Assessment")}</span>
                        <span className="block text-muted-foreground">
                          {tr(`Jaribio la ${s.attempt}`, `Attempt ${s.attempt}`)}, {date(s.submitted_at, true)}
                        </span>
                      </span>
                      <span className="text-muted-foreground">{SUBMISSION[s.status]}</span>
                      {s.score_percent !== null && <span className="font-heading font-bold text-usiku">{percent(s.score_percent)}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function SupportDialog({ versionId, learnerIds, onClose }: { versionId: string; learnerIds: string[]; onClose: (sent: boolean) => void }) {
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      title: [required(title)],
      message: [required(message)],
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    setBusy(true);
    try {
      const result = await api<{ sent_count: number }>("/notifications/targeted", {
        method: "POST",
        body: { version_id: versionId, learner_ids: learnerIds, title: title.trim(), message: message.trim() },
      });
      toast.success(
        tr(`Ujumbe umetumwa kwa wanafunzi ${result.sent_count}.`, result.sent_count === 1 ? "Sent to 1 learner." : `Sent to ${result.sent_count} learners.`),
      );
      onClose(true);
    } catch (err) {
      toast.error(errorText(err));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose(false)}>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{tr("Tuma ujumbe wa msaada", "Send a support note")}</DialogTitle>
          <DialogDescription>
            {tr(
              `Wanafunzi ${learnerIds.length} waliochaguliwa wataupata kama arifa ndani ya jukwaa. Hawawezi kuujibu.`,
              `The ${learnerIds.length} selected ${learnerIds.length === 1 ? "learner gets" : "learners get"} it as an in-app notification. They cannot reply.`,
            )}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={send} onInput={clearOnInput(setErrors)} className="space-y-4" noValidate>
          <div>
            <Label htmlFor="s-title">{tr("Kichwa", "Title")}</Label>
            <Input id="s-title" data-field="title" aria-invalid={!!errors.title} aria-describedby="s-title-error" className="mt-1.5 h-11" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)}  />
<FieldError id="s-title-error" message={errors.title} />
          </div>
          <div>
            <Label htmlFor="s-message">{tr("Ujumbe", "Message")}</Label>
            <Textarea
              id="s-message" data-field="message" aria-invalid={!!errors.message} aria-describedby="s-message-error"
              rows={5}
              className="mt-1.5"
              maxLength={5000}
              placeholder={tr("Mfano: Rudia somo la pili kabla ya kujaribu tena jaribio.", "Example: Go over lesson two again before retrying the quiz.")}
              value={message}
              onChange={(e) => setMessage(e.target.value)} 
            />
<FieldError id="s-message-error" message={errors.message} />
          </div>
          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              <Send /> {busy ? tr("Inatuma...", "Sending...") : tr("Tuma ujumbe", "Send note")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** The learners enrolled in one edition, with drill-down and targeted support (product definition, section 7). */
export function Roster({ versionId }: { versionId: string }) {
  const [page, setPage] = useState(1);
  const roster = useApi<Paged<RosterEntry>>(`/versions/${versionId}/learners`, { page, page_size: PAGE_SIZE });
  const [picked, setPicked] = useState<string[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [support, setSupport] = useState(false);
  const items = roster.data?.items ?? [];
  const pages = roster.data ? Math.ceil(roster.data.total / PAGE_SIZE) : 0;
  const allPicked = items.length > 0 && items.every((r) => picked.includes(r.user.id));

  if (roster.isPending) return <Skeleton className="h-40 w-full" />;
  if (roster.isError) return <ErrorState error={roster.error} retry={() => roster.refetch()} />;
  if (roster.data.total === 0) {
    return (
      <Empty
        title={tr("Hakuna mwanafunzi aliyejiunga bado", "No learners have enrolled yet")}
        hint={tr("Wanafunzi wa toleo hili wataonekana hapa wakishajiunga au kulipa.", "Learners of this edition appear here once they enrol or pay.")}
      />
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
        <p className="text-sm text-muted-foreground">
          {tr(`Wanafunzi ${roster.data.total}`, roster.data.total === 1 ? "1 learner" : `${roster.data.total} learners`)}
          {picked.length > 0 && tr(`, ${picked.length} wamechaguliwa`, `, ${picked.length} selected`)}
        </p>
        <Button className="h-10 px-4" disabled={picked.length === 0} onClick={() => setSupport(true)}>
          <Send /> {tr("Tuma ujumbe wa msaada", "Send a support note")}
        </Button>
      </div>
      <div className="overflow-x-auto rounded-2xl border bg-white">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--primary)]"
                  aria-label={tr("Chagua wote", "Select all")}
                  checked={allPicked}
                  onChange={(e) =>
                    setPicked(
                      e.target.checked
                        ? Array.from(new Set([...picked, ...items.map((r) => r.user.id)]))
                        : picked.filter((id) => !items.some((r) => r.user.id === id)),
                    )
                  }
                />
              </TableHead>
              <TableHead>{tr("Mwanafunzi", "Learner")}</TableHead>
              <TableHead>{tr("Maendeleo", "Progress")}</TableHead>
              <TableHead className="text-right">{tr("Alama", "Grade")}</TableHead>
              <TableHead>{tr("Alijiunga", "Enrolled")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((r) => (
              <TableRow key={r.user.id}>
                <TableCell>
                  <input
                    type="checkbox"
                    className="size-4 accent-[var(--primary)]"
                    aria-label={tr(`Chagua ${r.user.name}`, `Select ${r.user.name}`)}
                    checked={picked.includes(r.user.id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, r.user.id] : picked.filter((id) => id !== r.user.id))}
                  />
                </TableCell>
                <TableCell>
                  <button className="text-left hover:text-primary" onClick={() => setOpenId(r.user.id)}>
                    <span className="block font-medium">{r.user.name}</span>
                    <span className="block text-sm text-muted-foreground">{r.user.email}</span>
                  </button>
                </TableCell>
                <TableCell>
                  <span className="flex items-center gap-2">
                    <Progress value={r.enrollment.progress_percent} className="h-1.5 w-24" aria-hidden />
                    <span className="text-sm">
                      {r.enrollment.status === "completed" ? tr("Amemaliza", "Completed") : `${Math.round(r.enrollment.progress_percent)}%`}
                    </span>
                  </span>
                </TableCell>
                <TableCell className="text-right font-medium">{percent(r.enrollment.grade_percent)}</TableCell>
                <TableCell>{date(r.enrollment.enrolled_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 pt-4 text-sm text-muted-foreground">
          <Button variant="outline" size="lg" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            {tr("Iliyotangulia", "Previous")}
          </Button>
          {page} / {pages}
          <Button variant="outline" size="lg" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            {tr("Inayofuata", "Next")}
          </Button>
        </div>
      )}
      {openId && <LearnerRecord versionId={versionId} learnerId={openId} onClose={() => setOpenId(null)} />}
      {support && (
        <SupportDialog
          versionId={versionId}
          learnerIds={picked}
          onClose={(sent) => {
            setSupport(false);
            if (sent) setPicked([]);
          }}
        />
      )}
    </div>
  );
}
