"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Loader2, Paperclip } from "@/components/icons";
import { api } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import type { FileAccess } from "@/lib/types";

/** Opens a private file. The signed link lasts 5 minutes, so it is requested at the moment of the click. */
export function FileLink({ fileId, label }: { fileId: string; label?: string }) {
  const [busy, setBusy] = useState(false);
  async function open() {
    setBusy(true);
    // Open the tab synchronously so the browser treats it as the user's click, then point it at the file.
    const tab = window.open("", "_blank");
    try {
      const access = await api<FileAccess>(`/files/${fileId}/access`);
      if (tab) tab.location.href = access.url;
    } catch (e) {
      tab?.close();
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <button
      onClick={open}
      disabled={busy}
      className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm hover:border-primary hover:text-primary"
    >
      {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Paperclip className="size-3.5" />} {label ?? tr("Fungua faili", "Open file")}
    </button>
  );
}
