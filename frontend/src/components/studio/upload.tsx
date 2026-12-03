"use client";

import { useRef, useState } from "react";
import { toast } from "sonner";
import { FileUp } from "@/components/icons";
import { upload } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import { Progress } from "@/components/ui/progress";
import type { FilePurpose, FileRecord } from "@/lib/types";

export function Upload({
  purpose,
  accept,
  label,
  current,
  onUploaded,
}: {
  purpose: FilePurpose;
  accept: string;
  label: string;
  current?: string | null;
  onUploaded: (file: FileRecord) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [percent, setPercent] = useState(0);
  const [name, setName] = useState<string | null>(null);

  async function send(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setPercent(0);
    const form = new FormData();
    form.append("file", file);
    form.append("purpose", purpose);
    try {
      const record = await upload<FileRecord>(form, setPercent);
      toast.success(tr(`${record.name} imepakiwa.`, `${record.name} uploaded.`));
      setName(record.name);
      onUploaded(record);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <label className="flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed border-input px-4 py-4 focus-within:ring-2 focus-within:ring-ring focus-within:ring-offset-2 hover:border-primary hover:bg-anga">
      <FileUp className="size-5 shrink-0 text-primary" />
      <span className="min-w-0 flex-1">
        <span className="block font-medium">
          {busy ? tr(`Inapakia... ${percent}%`, `Uploading... ${percent}%`) : label}
        </span>
        {busy ? (
          <Progress value={percent} className="mt-2 h-1.5" aria-label={tr("Maendeleo ya kupakia", "Upload progress")} />
        ) : (
          <span className="block truncate text-sm text-muted-foreground">
            {name ?? current ?? tr("Hakuna faili lililochaguliwa", "No file selected")}
          </span>
        )}
      </span>
      <input ref={input} type="file" accept={accept} className="sr-only" disabled={busy} onChange={(e) => send(e.target.files?.[0])} />
    </label>
  );
}
