"use client";

import { useState } from "react";
import Link from "next/link";
import { tr } from "@/lib/i18n";
import { Check, ListOrdered } from "@/components/icons";
import { price } from "@/lib/sw";
import type { VersionSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Kanga } from "@/components/kanga";

// Covers ship with the site as static files, so they load without the file store and never
// expire. Local copies of the launch courses' first lesson thumbnails keep unlisted video links
// private.
const launchCovers: Record<string, string> = {
  "d2c2e2dd-4183-4843-b45d-2afd4e41fa4c": "/images/course-covers/business-opportunities.jpg",
  "e1494129-0007-4561-820b-4dd7c6ae46c2": "/images/course-covers/business-goals.jpg",
  "e3ea453a-461d-4810-bdcd-fef6a0990ec1": "/images/course-covers/digital-marketing.jpg",
  "79a75b84-ec7b-4116-91ab-ad9c49c731ff": "/images/course-covers/graphic-design.jpg",
};

// Course IDs differ between databases, so a course is also matched by how its title starts.
const coversByTitle: [string, string][] = [
  ["Kutambua Fursa", "/images/course-covers/business-opportunities.jpg"],
  ["Kuweka Malengo", "/images/course-covers/business-goals.jpg"],
  ["Digital Marketing", "/images/course-covers/digital-marketing.jpg"],
  ["Graphic Design", "/images/course-covers/graphic-design.jpg"],
  ["Artificial Intelligence", "/images/course-covers/ai.jpg"],
  ["Uza kwa WhatsApp", "/images/course-covers/whatsapp.jpg"],
  ["Pokea malipo", "/images/course-covers/payments.jpg"],
  ["Matangazo ya Instagram", "/images/course-covers/instagram.jpg"],
];

function staticCover(version: VersionSummary): string | undefined {
  const title = version.title ?? "";
  return (
    launchCovers[version.course_id] ?? coversByTitle.find(([start]) => title.startsWith(start))?.[1]
  );
}

export function CourseCover({ version, className }: { version: VersionSummary; className?: string }) {
  // Static cover first, then an uploaded one (a short-lived signed URL), then the pattern.
  const covers = [staticCover(version), version.thumbnail_url].filter(
    (src): src is string => Boolean(src),
  );
  const [failed, setFailed] = useState<string[]>([]);
  const cover = covers.find((src) => !failed.includes(src));
  return (
    <div className={cn("relative aspect-[5/3] overflow-hidden bg-anga", className)}>
      {cover ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={cover}
          src={cover}
          alt=""
          className="h-full w-full object-cover"
          onError={() => setFailed((seen) => [...seen, cover])}
        />
      ) : (
        <Kanga seed={version.course_id} />
      )}
    </div>
  );
}

export function CourseCard({ version, progress }: { version: VersionSummary; progress?: number }) {
  const units = version.public_outline?.length ?? 0;
  const href = version.owned ? `/jifunze/${version.id}` : `/kozi/${version.id}`;
  return (
    <Link
      href={href}
      className="group flex flex-col overflow-hidden rounded-2xl border bg-card transition-shadow hover:shadow-[0_10px_30px_-12px_rgba(24,37,120,0.35)]"
    >
      <CourseCover version={version} />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <h3 className="text-lg leading-snug font-bold text-usiku group-hover:text-primary">
          {version.title ?? tr("Kozi bila jina", "Untitled course")}
        </h3>
        {version.description && (
          <p className="line-clamp-2 text-sm text-muted-foreground">{version.description}</p>
        )}
        <div className="mt-auto flex items-center justify-between pt-3 text-sm">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <ListOrdered className="size-4" />
            {units === 1 ? tr("Sehemu 1", "1 unit") : tr(`Sehemu ${units}`, `${units} units`)}
          </span>
          {version.owned ? (
            <span className="flex items-center gap-1 font-semibold text-success">
              <Check className="size-4" />{" "}
              {progress !== undefined
                ? tr(`${Math.round(progress)}% umemaliza`, `${Math.round(progress)}% complete`)
                : tr("Unaimiliki", "Owned")}
            </span>
          ) : (
            <span className={cn("font-heading font-bold", version.access_type === "free" ? "text-success" : "text-usiku")}>
              {price(version)}
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}

export function CourseGridSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="overflow-hidden rounded-2xl border">
          <div className="aspect-[5/3] animate-pulse bg-muted" />
          <div className="space-y-2 p-4">
            <div className="h-5 w-3/4 animate-pulse rounded bg-muted" />
            <div className="h-4 w-full animate-pulse rounded bg-muted" />
          </div>
        </div>
      ))}
    </div>
  );
}
