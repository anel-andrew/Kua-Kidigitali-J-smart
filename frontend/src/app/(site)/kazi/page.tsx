"use client";

import Link from "next/link";
import { useQueries } from "@tanstack/react-query";
import { Link2 } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { SUBMISSION, date, percent } from "@/lib/sw";
import type { Paged, Submission, SubmissionDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { FileLink } from "@/components/file-link";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

function Portfolio() {
  const { user } = useAuth();
  const portfolio = useApi<Paged<Submission>>("/me/portfolio", { page_size: 50 });
  const items = portfolio.data?.items ?? [];
  const details = useQueries({
    queries: items.map((s) => ({
      queryKey: [`/submissions/${s.id}`, null, user?.id ?? null],
      queryFn: () => api<SubmissionDetail>(`/submissions/${s.id}`),
    })),
  });

  return (
    <Page>
      <PageHeader
        title={tr("Kazi zangu", "My work")}
        lead={tr(
          "Kazi zote za vitendo ulizowasilisha, pamoja na mrejesho wa wakufunzi. Zitumie kuonyesha unachoweza kufanya.",
          "All the practical work you have submitted, with your tutors' feedback. Use it to show what you can do.",
        )}
      />
      {portfolio.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : portfolio.isError ? (
        <ErrorState error={portfolio.error} retry={() => portfolio.refetch()} />
      ) : items.length === 0 ? (
        <Empty
          title={tr("Hujawasilisha kazi ya vitendo bado", "You have not submitted any practical work yet")}
          hint={tr(
            "Kazi za vitendo ziko ndani ya kozi. Ukiwasilisha ya kwanza itaonekana hapa.",
            "Practical work is found inside your courses. Your first submission will appear here.",
          )}
        >
          <Link href="/jifunze" className="font-semibold text-primary hover:underline">
            {tr("Nenda kwenye kozi zako", "Go to your courses")}
          </Link>
        </Empty>
      ) : (
        <ul className="grid gap-5 md:grid-cols-2">
          {items.map((s, i) => {
            const a = details[i]?.data?.assessment;
            return (
              <li key={s.id} className="flex flex-col rounded-2xl border p-5">
                <div className="flex items-start justify-between gap-3">
                  <h2 className="text-lg font-bold text-usiku">{a?.title ?? tr("Kazi ya vitendo", "Practical work")}</h2>
                  {s.score_percent !== null && (
                    <span className="font-heading text-2xl font-extrabold text-usiku">{percent(s.score_percent)}</span>
                  )}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                  <Badge
                    variant="outline"
                    className={cn(
                      s.status === "graded" && "border-success/40 text-success",
                      s.status === "revision_requested" && "border-warning/40 text-warning",
                    )}
                  >
                    {SUBMISSION[s.status]}
                  </Badge>
                  <span>{date(s.submitted_at)}</span>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  {s.file_ids.map((f, n) => (
                    <FileLink key={f} fileId={f} label={tr(`Faili ${n + 1}`, `File ${n + 1}`)} />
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
                {s.feedback && (
                  <blockquote className="mt-4 border-l-4 border-primary bg-anga px-4 py-3 text-sm whitespace-pre-wrap">
                    {s.feedback}
                  </blockquote>
                )}
                {a && s.status === "revision_requested" && (
                  <Link
                    href={`/jifunze/${a.version_id}?sehemu=${a.unit_id}`}
                    className="mt-4 text-sm font-semibold text-primary hover:underline"
                  >
                    {tr("Rekebisha na uwasilishe tena", "Revise and resubmit")}
                  </Link>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Page>
  );
}

export default function PortfolioPage() {
  return (
    <Protected roles={["learner"]}>
      <Portfolio />
    </Protected>
  );
}
