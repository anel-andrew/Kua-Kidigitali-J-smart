"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, Check, Infinity as InfinityIcon, Lock, MessageCircle, Smartphone } from "@/components/icons";
import { ApiError, api, idempotencyKey } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi, useVersion } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { date, errorText, price } from "@/lib/sw";
import type { Enrollment, Paged, Payment, VersionSummary } from "@/lib/types";
import { CourseCover } from "@/components/course-card";
import { ErrorState, Page, usePageTitle } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

export default function CourseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const version = useVersion(id);
  usePageTitle(version.data?.title);
  const editions = useApi<Paged<VersionSummary>>(
    version.data ? `/courses/${version.data.course_id}/versions` : null,
    undefined,
    { enabled: !!user },
  );
  const [busy, setBusy] = useState(false);
  // One key per page visit: pressing "pay" twice reopens the same checkout instead of charging twice.
  const payKey = useRef<string | null>(null);

  if (version.isPending) {
    return (
      <Page>
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="mt-6 h-72 w-full" />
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
  const outline = v.public_outline ?? [];
  const newer = editions.data?.items.find((e) => e.version_number > v.version_number && e.status === "published");

  async function start() {
    if (!user) {
      router.push(`/jisajili?next=${encodeURIComponent(`/kozi/${id}`)}`);
      return;
    }
    setBusy(true);
    try {
      if (v.access_type === "free") {
        await api<Enrollment>(`/versions/${v.id}/enroll`, { method: "POST" });
        await queryClient.invalidateQueries();
        toast.success(tr("Umejiunga. Karibu darasani.", "You're enrolled. Welcome to class."));
        router.push(`/jifunze/${v.id}`);
      } else {
        payKey.current ??= idempotencyKey();
        const payment = await api<Payment>("/payments", {
          method: "POST",
          body: { version_id: v.id },
          headers: { "Idempotency-Key": payKey.current },
        });
        // A finished attempt must not be replayed: the same key would return the same dead payment.
        if (payment.status === "failed" || payment.status === "cancelled") payKey.current = null;
        router.push(`/malipo/${payment.id}`);
      }
    } catch (e) {
      // 502: the provider refused and the payment is marked failed. Keep the key for an outage (503)
      // or a dropped connection, where repeating it reopens the same checkout.
      if (e instanceof ApiError && e.status === 502) payKey.current = null;
      if (e instanceof ApiError && e.code === "ALREADY_OWNED") router.push(`/jifunze/${v.id}`);
      else toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="bg-usiku text-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[1fr_22rem]">
          <div>
            <Link href="/kozi" className="mb-5 inline-flex items-center gap-1.5 text-sm font-medium text-white/75 hover:text-white">
              <ArrowLeft className="size-4" /> {tr("Kozi zote", "All courses")}
            </Link>
            <div className="flex flex-wrap gap-2">
              {v.status === "archived" && <Badge variant="secondary">{tr("Toleo la zamani", "Older edition")}</Badge>}
              {v.version_number > 1 && <Badge variant="secondary">{tr(`Toleo la ${v.version_number}`, `Edition ${v.version_number}`)}</Badge>}
              {v.tags.map((t) => (
                <Link key={t} href={`/kozi?tag=${encodeURIComponent(t)}`}>
                  <Badge className="bg-white/15 text-white hover:bg-white/25">{t}</Badge>
                </Link>
              ))}
            </div>
            <h1 className="mt-4 text-4xl leading-tight font-extrabold sm:text-5xl">{v.title}</h1>
            {v.description && <p className="mt-4 max-w-2xl text-lg text-white/80">{v.description}</p>}
            {v.published_at && (
              <p className="mt-6 text-sm text-white/60">
                {tr(`Ilichapishwa ${date(v.published_at)}`, `Published ${date(v.published_at)}`)}
              </p>
            )}
          </div>
        </div>
      </section>

      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-10 sm:px-6 lg:grid-cols-[1fr_22rem]">
        <div className="order-2 lg:order-1">
          {newer && (
            <div className="mb-8 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/30 bg-anga px-4 py-3 text-sm">
              <span>
                {tr(
                  `Kuna toleo jipya la kozi hii (toleo la ${newer.version_number}). Linanunuliwa kivyake.`,
                  `There is a newer edition of this course (edition ${newer.version_number}). It is bought separately.`,
                )}
              </span>
              <Link href={`/kozi/${newer.id}`} className="font-semibold text-primary hover:underline">
                {tr("Tazama toleo jipya", "View the new edition")}
              </Link>
            </div>
          )}
          <h2 className="text-2xl font-extrabold text-usiku">{tr("Utakachojifunza", "What you will learn")}</h2>
          {outline.length === 0 ? (
            <p className="mt-4 text-muted-foreground">
              {tr("Muhtasari wa kozi hii haujawekwa bado.", "This course does not have an outline yet.")}
            </p>
          ) : (
            <ol className="mt-6">
              {outline.map((item, i) => (
                <li key={item.position} className="relative flex gap-4 pb-6 last:pb-0">
                  {i < outline.length - 1 && (
                    <span className="absolute top-9 left-[1.0625rem] h-[calc(100%-2.25rem)] w-0.5 bg-border" />
                  )}
                  <span className="grid size-9 shrink-0 place-items-center rounded-full border-2 border-usiku font-heading text-sm font-bold text-usiku">
                    {i + 1}
                  </span>
                  <div className="flex flex-1 items-center justify-between gap-3 pt-1.5">
                    <span className="font-medium">{item.title}</span>
                    {!v.owned && i > 0 && (
                      <>
                        <Lock className="size-4 text-muted-foreground" />
                        <span className="sr-only">{tr("Imefungwa", "Locked")}</span>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          )}
          {v.release_notes && (
            <>
              <h2 className="mt-12 text-2xl font-extrabold text-usiku">
                {tr("Mapya katika toleo hili", "What's new in this edition")}
              </h2>
              <p className="somo mt-3 text-muted-foreground">{v.release_notes}</p>
            </>
          )}
        </div>

        <aside className="order-1 lg:order-2 lg:-mt-40">
          <div className="sticky top-20 overflow-hidden rounded-2xl border bg-white shadow-[0_20px_50px_-20px_rgba(24,37,120,0.4)]">
            <CourseCover version={v} />
            <div className="p-5">
              {v.owned ? (
                <>
                  <p className="flex items-center gap-2 font-semibold text-success">
                    <Check className="size-5" /> {tr("Unamiliki kozi hii", "You own this course")}
                  </p>
                  <Button className="mt-4 h-12 w-full rounded-xl text-base" asChild>
                    <Link href={`/jifunze/${v.id}`}>{tr("Endelea kujifunza", "Continue learning")}</Link>
                  </Button>
                </>
              ) : user && user.role !== "learner" ? (
                <p className="text-sm text-muted-foreground">
                  {tr(
                    "Unaona ukurasa huu kama mwanafunzi atakavyouona. Wanafunzi pekee ndio hujiunga na kozi.",
                    "You are seeing this page as a learner would. Only learners can enrol in courses.",
                  )}
                </p>
              ) : (
                <>
                  <p className="font-heading text-3xl font-extrabold text-usiku">{price(v)}</p>
                  <Button
                    className="mt-4 h-12 w-full rounded-xl text-base"
                    onClick={start}
                    loading={busy}
                    disabled={busy || v.status !== "published"}
                  >
                    {busy
                      ? tr("Subiri...", "Please wait...")
                      : v.access_type === "free"
                        ? tr("Jiunge bure", "Enrol for free")
                        : tr(`Lipa ${price(v)}`, `Pay ${price(v)}`)}
                  </Button>
                  {v.status !== "published" && (
                    <p className="mt-2 text-sm text-muted-foreground">
                      {tr("Toleo hili halipokei wanafunzi wapya.", "This edition is not taking new learners.")}
                    </p>
                  )}
                </>
              )}
              <ul className="mt-5 space-y-2.5 text-sm text-muted-foreground">
                <li className="flex gap-2.5">
                  <InfinityIcon className="size-4.5 shrink-0 text-usiku" />
                  {v.access_type === "free"
                    ? tr("Ni yako milele ukishajiunga", "Yours forever once you enrol")
                    : tr("Lipa mara moja, ni yako milele", "Pay once, yours forever")}
                </li>
                <li className="flex gap-2.5">
                  <Smartphone className="size-4.5 shrink-0 text-usiku" />{" "}
                  {tr("Inafanya kazi vizuri kwenye simu", "Works well on a phone")}
                </li>
                <li className="flex gap-2.5">
                  <MessageCircle className="size-4.5 shrink-0 text-usiku" />{" "}
                  {tr("Msaidizi wa AI kwa Kiswahili", "AI tutor in Swahili")}
                </li>
              </ul>
            </div>
          </div>
        </aside>
      </div>
    </>
  );
}
