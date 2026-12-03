"use client";

import { useApi, useVersionTitles } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { PAYMENT_STATUS, date, tzs } from "@/lib/sw";
import type { Paged, Payment, Revenue } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Stat } from "@/components/studio/stat";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

function RevenueView() {
  const revenue = useApi<Revenue>("/analytics/revenue");
  const payments = useApi<Paged<Payment>>("/payments", { page_size: 50 });
  const titles = useVersionTitles(payments.data?.items.map((p) => p.version_id) ?? []);
  const r = revenue.data;
  const top = Math.max(1, ...(r?.by_version.map((v) => v.revenue_tzs) ?? []));

  return (
    <Page>
      <PageHeader
        title={tr("Mapato", "Revenue")}
        lead={tr(
          "Malipo yaliyothibitishwa na Snippe pekee ndiyo yanayohesabiwa kama mapato.",
          "Only payments confirmed by Snippe are counted as revenue.",
        )}
      />
      {revenue.isError ? (
        <ErrorState error={revenue.error} retry={() => revenue.refetch()} />
      ) : !r ? (
        <Skeleton className="h-32 w-full" />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label={tr("Mapato yote", "Total revenue")} value={tzs(r.revenue_tzs)} className="border-primary bg-anga" />
            <Stat label={tr("Malipo yaliyofanikiwa", "Successful payments")} value={r.succeeded} />
            <Stat label={tr("Yanayosubiri", "Pending")} value={r.pending} />
            <Stat label={tr("Yaliyoshindikana au kughairiwa", "Failed or cancelled")} value={r.failed + r.cancelled} />
          </div>
          <h2 className="mt-12 text-2xl font-extrabold text-usiku">{tr("Mapato kwa kozi", "Revenue by course")}</h2>
          {r.by_version.length === 0 ? (
            <div className="mt-4">
              <Empty
                title={tr("Hakuna mapato bado", "No revenue yet")}
                hint={tr(
                  "Kozi za kulipia zitaonekana hapa mwanafunzi wa kwanza akilipa.",
                  "Paid courses will appear here once the first learner pays.",
                )}
              />
            </div>
          ) : (
            <ul className="mt-4 space-y-3">
              {r.by_version.map((v) => (
                <li key={v.version_id} className="rounded-xl border bg-white p-4">
                  <div className="flex flex-wrap justify-between gap-2">
                    <span className="font-semibold">{v.title ?? tr("Kozi", "Course")}</span>
                    <span className="font-heading font-bold text-usiku">
                      {tzs(v.revenue_tzs)}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        {tr(`(malipo ${v.payments})`, v.payments === 1 ? "(1 payment)" : `(${v.payments} payments)`)}
                      </span>
                    </span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted">
                    <div className="h-full rounded-full bg-primary" style={{ width: `${(v.revenue_tzs / top) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      <h2 className="mt-12 text-2xl font-extrabold text-usiku">{tr("Malipo ya hivi karibuni", "Recent payments")}</h2>
      <div className="mt-4">
        {payments.isPending ? (
          <Skeleton className="h-32 w-full" />
        ) : payments.isError ? (
          <ErrorState error={payments.error} retry={() => payments.refetch()} />
        ) : payments.data.items.length === 0 ? (
          <Empty title={tr("Hakuna malipo yaliyoanzishwa bado", "No payments have been started yet")} />
        ) : (
          <div className="overflow-x-auto rounded-2xl border bg-white">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{tr("Tarehe", "Date")}</TableHead>
                  <TableHead>{tr("Kozi", "Course")}</TableHead>
                  <TableHead className="text-right">{tr("Kiasi", "Amount")}</TableHead>
                  <TableHead>{tr("Hali", "Status")}</TableHead>
                  <TableHead>{tr("Kumbukumbu", "Reference")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {payments.data.items.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell>{date(p.created_at, true)}</TableCell>
                    <TableCell className="font-medium">{titles[p.version_id]}</TableCell>
                    <TableCell className="text-right">{tzs(p.amount_tzs)}</TableCell>
                    <TableCell
                      className={cn(
                        "font-medium",
                        p.status === "succeeded" && "text-success",
                        p.status === "failed" && "text-destructive",
                      )}
                    >
                      {PAYMENT_STATUS[p.status]}
                    </TableCell>
                    <TableCell className="text-muted-foreground">{p.provider_reference ?? ""}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </Page>
  );
}

export default function RevenuePage() {
  return (
    <Protected roles={["super_admin"]}>
      <RevenueView />
    </Protected>
  );
}
