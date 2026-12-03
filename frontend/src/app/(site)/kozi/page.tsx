"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Search, X } from "@/components/icons";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import type { Paged, VersionSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CourseCard, CourseGridSkeleton } from "@/components/course-card";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Segmented } from "@/components/segmented";
import { Button } from "@/components/ui/button";

const ACCESS = [
  { value: "", sw: "Zote", en: "All" },
  { value: "free", sw: "Za bure", en: "Free" },
  { value: "paid", sw: "Za kulipia", en: "Paid" },
];
const PAGE_SIZE = 12;

function Catalogue() {
  const router = useRouter();
  const params = useSearchParams();
  const search = params.get("search") ?? "";
  const access = params.get("access_type") ?? "";
  const tag = params.get("tag") ?? "";
  const page = Math.max(1, Math.floor(Number(params.get("page"))) || 1);
  const [term, setTerm] = useState(search);

  const set = (changes: Record<string, string>) => {
    // Read the address bar, not the render-time params: this also runs from a timer, after the
    // filters may have been cleared.
    const next = new URLSearchParams(window.location.search);
    next.delete("page");
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    router.replace(`/kozi?${next}`, { scroll: false });
  };

  // Typing filters the list after a short pause, without a submit.
  useEffect(() => {
    if (term === search) return;
    const t = setTimeout(() => set({ search: term.trim() }), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [term]);

  const courses = useApi<Paged<VersionSummary>>("/courses", {
    search,
    access_type: access,
    tag,
    page,
    page_size: PAGE_SIZE,
  });
  const tags = Array.from(new Set(courses.data?.items.flatMap((v) => v.tags) ?? [])).slice(0, 10);
  const pages = courses.data ? Math.ceil(courses.data.total / PAGE_SIZE) : 0;

  return (
    <Page>
      <PageHeader
        title={tr("Kozi", "Courses")}
        lead={tr(
          "Ujuzi wa kidijitali unaoweza kuutumia kwenye biashara yako wiki hii.",
          "Digital skills you can put to work in your business this week.",
        )}
      />
      <div className="flex flex-wrap items-center gap-3 pb-4">
        <div className="relative min-w-64 flex-1">
          <Search className="absolute top-1/2 left-3.5 size-4.5 -translate-y-1/2 text-muted-foreground" />
          <label htmlFor="search" className="sr-only">
            {tr("Tafuta kozi", "Search courses")}
          </label>
          <input
            id="search"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            placeholder={tr("Tafuta kwa jina la kozi", "Search by course name")}
            className="h-11 w-full rounded-xl border border-input bg-white pr-10 pl-10 outline-none focus:border-primary"
          />
          {term && (
            <button
              onClick={() => setTerm("")}
              aria-label={tr("Futa utafutaji", "Clear search")}
              className="absolute top-1/2 right-1 -translate-y-1/2 p-3 text-muted-foreground hover:text-foreground"
            >
              <X className="size-4" />
            </button>
          )}
        </div>
        <Segmented
          label={tr("Chuja kwa bei", "Filter by price")}
          value={access}
          onChange={(v) => set({ access_type: v })}
          options={ACCESS.map((a) => ({ value: a.value, label: tr(a.sw, a.en) }))}
        />
      </div>
      {(tags.length > 0 || tag) && (
        <div className="flex flex-wrap gap-2 pb-6" role="group" aria-label={tr("Chuja kwa mada", "Filter by topic")}>
          {(tag && !tags.includes(tag) ? [tag, ...tags] : tags).map((t) => (
            <button
              key={t}
              aria-pressed={tag === t}
              onClick={() => set({ tag: tag === t ? "" : t })}
              className={cn(
                "min-h-10 rounded-full border px-3.5 py-1 text-sm",
                tag === t ? "border-primary bg-primary text-white" : "border-input hover:border-primary",
              )}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      {courses.isPending ? (
        <CourseGridSkeleton count={6} />
      ) : courses.isError ? (
        <ErrorState error={courses.error} retry={() => courses.refetch()} />
      ) : courses.data.items.length === 0 ? (
        <Empty
          title={
            search || access || tag
              ? tr("Hakuna kozi inayolingana", "No courses match")
              : tr("Hakuna kozi zilizochapishwa bado", "No courses have been published yet")
          }
          hint={
            search || access || tag
              ? tr("Jaribu neno jingine au ondoa vichujio.", "Try a different word or clear the filters.")
              : tr("Rudi hivi karibuni.", "Check back soon.")
          }
        >
          {(search || access || tag) && (
            <Button variant="outline" size="lg" onClick={() => {
                setTerm("");
                router.replace("/kozi");
              }}>
              {tr("Ondoa vichujio", "Clear filters")}
            </Button>
          )}
        </Empty>
      ) : (
        <>
          <p className="pb-4 text-sm text-muted-foreground" aria-live="polite">
            {courses.data.total === 1
              ? tr("Kozi 1", "1 course")
              : tr(`Kozi ${courses.data.total}`, `${courses.data.total} courses`)}
          </p>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {courses.data.items.map((v) => (
              <CourseCard key={v.id} version={v} />
            ))}
          </div>
          {pages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-10">
              <Button
                variant="outline"
                size="lg"
                disabled={page <= 1}
                onClick={() => router.replace(`/kozi?${new URLSearchParams({ ...Object.fromEntries(params), page: String(page - 1) })}`)}
              >
                {tr("Iliyotangulia", "Previous")}
              </Button>
              <span className="text-sm text-muted-foreground">
                {tr(`Ukurasa ${page} kati ya ${pages}`, `Page ${page} of ${pages}`)}
              </span>
              <Button
                variant="outline"
                size="lg"
                disabled={page >= pages}
                onClick={() => router.replace(`/kozi?${new URLSearchParams({ ...Object.fromEntries(params), page: String(page + 1) })}`)}
              >
                {tr("Inayofuata", "Next")}
              </Button>
            </div>
          )}
        </>
      )}
    </Page>
  );
}

export default function CataloguePage() {
  return (
    <Suspense>
      <Catalogue />
    </Suspense>
  );
}
