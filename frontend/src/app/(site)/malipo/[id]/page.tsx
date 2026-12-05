"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { CircleCheck, CircleX, ExternalLink, Loader2 } from "@/components/icons";
import { useApi, useVersion } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { tzs } from "@/lib/sw";
import type { Payment } from "@/lib/types";
import { Protected } from "@/components/protected";
import { ErrorState, Page, usePageTitle } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

function PaymentStatus() {
  usePageTitle(tr("Malipo", "Payment"));
  const { id } = useParams<{ id: string }>();
  // Returning from the checkout page never unlocks anything; only the server's confirmation does.
  // So this page keeps asking until the payment settles.
  const payment = useApi<Payment>(`/payments/${id}`, undefined, {
    refetchInterval: (q) => (q.state.data?.status === "pending" ? 4000 : false),
  });
  const version = useVersion(payment.data?.version_id ?? null);
  // Once the payment settles, drop cached course and enrolment data so "Pay" does not linger.
  const queryClient = useQueryClient();
  const settled = payment.data?.status === "succeeded";
  useEffect(() => {
    if (settled) queryClient.invalidateQueries({ predicate: (q) => !String(q.queryKey[0]).startsWith("/payments/") });
  }, [settled, queryClient]);

  if (payment.isPending) {
    return (
      <Page className="max-w-xl">
        <Skeleton className="h-64 w-full" />
      </Page>
    );
  }
  if (payment.isError) {
    return (
      <Page className="max-w-xl">
        <ErrorState error={payment.error} retry={() => payment.refetch()} />
      </Page>
    );
  }
  const p = payment.data;

  return (
    <Page className="max-w-xl">
      <div className="rounded-3xl border p-8 text-center" aria-live="polite">
        {p.status === "pending" && (
          <>
            <Loader2 className="mx-auto size-10 animate-spin text-primary" />
            <h1 className="mt-5 text-3xl font-extrabold text-usiku">
              {tr("Tunasubiri malipo yako", "Waiting for your payment")}
            </h1>
            <p className="mt-2 text-muted-foreground">
              {tr(
                `Lipa ${tzs(p.amount_tzs)} kwa ${version.data?.title ?? "kozi hii"} kwenye ukurasa wa malipo. Ukurasa huu utajisasisha wenyewe malipo yakithibitishwa.`,
                `Pay ${tzs(p.amount_tzs)} for ${version.data?.title ?? "this course"} on the payment page. This page will update by itself once the payment is confirmed.`,
              )}
            </p>
            {p.checkout_url && (
              <Button className="mt-6 h-12 rounded-xl px-6 text-base" asChild>
                <a href={p.checkout_url} target="_blank" rel="noreferrer">
                  {tr("Fungua ukurasa wa malipo", "Open the payment page")} <ExternalLink />
                </a>
              </Button>
            )}
            <p className="mt-4 text-sm text-muted-foreground">
              {tr(
                "Umeshalipa? Uthibitisho unaweza kuchukua dakika chache. Huhitaji kulipa tena.",
                "Already paid? Confirmation can take a few minutes. You do not need to pay again.",
              )}
            </p>
          </>
        )}
        {p.status === "succeeded" && (
          <>
            <CircleCheck className="mx-auto size-12 text-success" />
            <h1 className="mt-5 text-3xl font-extrabold text-usiku">
              {tr("Malipo yamethibitishwa", "Payment confirmed")}
            </h1>
            <p className="mt-2 text-muted-foreground">
              {tr(
                `${version.data?.title ?? "Kozi"} sasa ni yako milele. Umelipa ${tzs(p.amount_tzs)}.`,
                `${version.data?.title ?? "The course"} is now yours forever. You paid ${tzs(p.amount_tzs)}.`,
              )}
            </p>
            <Button className="mt-6 h-12 rounded-xl px-6 text-base" asChild>
              <Link href={`/jifunze/${p.version_id}`}>{tr("Anza kujifunza", "Start learning")}</Link>
            </Button>
          </>
        )}
        {(p.status === "failed" || p.status === "cancelled") && (
          <>
            <CircleX className="mx-auto size-12 text-destructive" />
            <h1 className="mt-5 text-3xl font-extrabold text-usiku">
              {p.status === "failed"
                ? tr("Malipo hayakukamilika", "Payment was not completed")
                : tr("Malipo yameghairiwa", "Payment cancelled")}
            </h1>
            <p className="mt-2 text-muted-foreground">
              {tr(
                "Hujakatwa fedha kwa jaribio hili. Unaweza kuanza upya.",
                "You were not charged for this attempt. You can start again.",
              )}
            </p>
            <Button className="mt-6 h-12 rounded-xl px-6 text-base" asChild>
              <Link href={`/kozi/${p.version_id}`}>{tr("Rudi kwenye kozi", "Back to the course")}</Link>
            </Button>
          </>
        )}
        {p.provider_reference && (
          <p className="mt-8 text-xs text-muted-foreground">
            {tr("Kumbukumbu ya muamala", "Transaction reference")}: {p.provider_reference}
          </p>
        )}
      </div>
    </Page>
  );
}

export default function PaymentPage() {
  return (
    <Protected roles={["learner"]}>
      <PaymentStatus />
    </Protected>
  );
}
