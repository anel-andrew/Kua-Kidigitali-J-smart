"use client";

import { ExternalLink } from "@/components/icons";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { RESOURCE } from "@/lib/sw";
import type { FileAccess, Resource } from "@/lib/types";
import { ErrorState } from "@/components/states";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Skeleton } from "@/components/ui/skeleton";

function youtubeId(url: string): string | null {
  try {
    const u = new URL(url);
    if (u.hostname === "youtu.be") return u.pathname.slice(1) || null;
    if (u.pathname.startsWith("/embed/") || u.pathname.startsWith("/shorts/")) return u.pathname.split("/")[2] ?? null;
    return u.searchParams.get("v");
  } catch {
    return null;
  }
}

function drivePreview(url: string): string | null {
  const file = url.match(/drive\.google\.com\/file\/d\/([\w-]+)/);
  if (file) return `https://drive.google.com/file/d/${file[1]}/preview`;
  const doc = url.match(/docs\.google\.com\/(document|presentation|spreadsheets)\/d\/([\w-]+)/);
  if (doc) return `https://docs.google.com/${doc[1]}/d/${doc[2]}/preview`;
  return null;
}

/** Private files are reached through a signed link that expires after 5 minutes, so fetch it fresh. */
function PrivateFile({ fileId, kind }: { fileId: string; kind: "pdf" | "video" }) {
  const access = useApi<FileAccess>(`/files/${fileId}/access`, undefined, { staleTime: 4 * 60_000, gcTime: 4 * 60_000 });
  if (access.isPending) return <Skeleton className="aspect-video w-full rounded-2xl" />;
  if (access.isError) return <ErrorState error={access.error} retry={() => access.refetch()} />;
  if (kind === "video") {
    return <video controls preload="metadata" src={access.data.url} className="aspect-video w-full rounded-2xl bg-black" />;
  }
  return (
    <div>
      <a
        href={access.data.url}
        target="_blank"
        rel="noreferrer"
        className="mb-3 inline-flex items-center gap-1.5 text-sm font-semibold text-primary hover:underline"
      >
        <ExternalLink className="size-4" /> {tr("Fungua PDF kwenye ukurasa mpya", "Open the PDF in a new tab")}
      </a>
      <iframe src={access.data.url} title={tr("PDF ya somo", "Lesson PDF")} className="h-[75vh] w-full rounded-2xl border" />
    </div>
  );
}

export function ResourceView({ resource }: { resource: Resource }) {
  const yt = resource.type === "youtube" && resource.url ? youtubeId(resource.url) : null;
  const drive = resource.type === "drive" && resource.url ? drivePreview(resource.url) : null;
  return (
    <article>
      <p className="text-sm font-medium text-primary">{RESOURCE[resource.type]}</p>
      <h1 className="mt-1 text-3xl font-extrabold text-usiku sm:text-4xl">{resource.title}</h1>
      <div className="mt-8">
        {resource.type === "text" && <div className="somo text-[1.0625rem]">{resource.text}</div>}
        {resource.type === "pdf" && resource.file_id && <PrivateFile fileId={resource.file_id} kind="pdf" />}
        {resource.type === "video_upload" && resource.file_id && <PrivateFile fileId={resource.file_id} kind="video" />}
        {yt && (
          <iframe
            src={`https://www.youtube-nocookie.com/embed/${yt}`}
            title={resource.title}
            allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen"
            className="aspect-video w-full rounded-2xl border"
          />
        )}
        {drive && <iframe src={drive} title={resource.title} className="h-[70vh] w-full rounded-2xl border" />}
        {(resource.type === "youtube" || resource.type === "drive") && resource.url && (
          <a
            href={resource.url}
            target="_blank"
            rel="noreferrer"
            className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-primary hover:underline"
          >
            <ExternalLink className="size-4" />
            {resource.type === "youtube" ? tr("Tazama kwenye YouTube", "Watch on YouTube") : tr("Fungua kwenye Google Drive", "Open in Google Drive")}
          </a>
        )}
      </div>
      {resource.transcript && (
        <Accordion type="single" collapsible className="mt-8 rounded-xl border px-4">
          <AccordionItem value="t" className="border-0">
            <AccordionTrigger className="font-semibold">{tr("Soma maandishi ya video", "Read the video transcript")}</AccordionTrigger>
            <AccordionContent>
              <div className="somo">{resource.transcript}</div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      )}
    </article>
  );
}
