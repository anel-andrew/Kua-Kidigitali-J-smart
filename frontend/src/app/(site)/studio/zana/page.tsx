"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ExternalLink, Pencil, Plus, Trash2 } from "@/components/icons";
import { ApiError, api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import type { Tool } from "@/lib/types";
import { Empty, ErrorState, Page, PageHeader } from "@/components/states";
import { Confirm } from "@/components/studio/confirm";
import { FieldError } from "@/components/states";
import { clearOnInput, focusFirstInvalid, problems, httpsUrl, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

function ToolDialog({ tool, onClose, onSaved }: { tool?: Tool; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(tool?.name ?? "");
  const [url, setUrl] = useState(tool?.url ?? "");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      name: [required(name)],
      url: [required(url), httpsUrl(url)],
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    setBusy(true);
    try {
      const body = { name: name.trim(), url: url.trim() };
      if (tool) await api(`/tools/${tool.id}`, { method: "PATCH", body });
      else await api("/tools", { method: "POST", body });
      toast.success(tr("Zana imehifadhiwa.", "Tool saved."));
      onSaved();
      onClose();
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">
            {tool ? tr("Hariri zana", "Edit tool") : tr("Ongeza zana", "Add a tool")}
          </DialogTitle>
          <DialogDescription>
            {tr(
              "Kiungo cha zana ya nje kama Canva au Google Sheets. Mwanafunzi anaifungua, anafanya kazi huko, kisha anawasilisha faili au kiungo.",
              "A link to an outside tool such as Canva or Google Sheets. The learner opens it, works there, then submits a file or link.",
            )}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={save} onInput={clearOnInput(setErrors)} className="space-y-4" noValidate>
          <div>
            <Label htmlFor="t-name">{tr("Jina la zana", "Tool name")}</Label>
            <Input id="t-name" data-field="name" aria-invalid={!!errors.name} aria-describedby="t-name-error" className="mt-1.5 h-11" value={name} onChange={(e) => setName(e.target.value)}  />
<FieldError id="t-name-error" message={errors.name} />
          </div>
          <div>
            <Label htmlFor="t-url">{tr("Kiungo", "Link")}</Label>
            <Input id="t-url" data-field="url" aria-invalid={!!errors.url} aria-describedby="t-url-error" type="url" placeholder="https://" className="mt-1.5 h-11" value={url} onChange={(e) => setUrl(e.target.value)}  />
<FieldError id="t-url-error" message={errors.url} />
          </div>
          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              {busy ? tr("Inahifadhi...", "Saving...") : tr("Hifadhi zana", "Save tool")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function ToolsPage() {
  const queryClient = useQueryClient();
  const tools = useApi<Tool[]>("/tools");
  const [dialog, setDialog] = useState<{ tool?: Tool } | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["/tools"] });

  async function remove(tool: Tool) {
    try {
      await api(`/tools/${tool.id}`, { method: "DELETE" });
      toast.success(tr("Zana imefutwa.", "Tool deleted."));
      refresh();
    } catch (e) {
      toast.error(
        e instanceof ApiError && e.status === 409
          ? tr("Zana hii inatumika kwenye sehemu ya kozi. Iondoe huko kwanza.", "This tool is attached to a course unit. Detach it there first.")
          : errorText(e),
      );
    }
  }

  return (
    <Page>
      <PageHeader
        title={tr("Zana za nje", "External tools")}
        lead={tr(
          "Orodha moja ya zana ambazo wakufunzi huziambatisha kwenye sehemu za kozi.",
          "One shared list of tools that tutors attach to course units.",
        )}
      >
        <Button className="h-11 px-4" onClick={() => setDialog({})}>
          <Plus /> {tr("Ongeza zana", "Add a tool")}
        </Button>
      </PageHeader>
      {tools.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : tools.isError ? (
        <ErrorState error={tools.error} retry={() => tools.refetch()} />
      ) : tools.data.length === 0 ? (
        <Empty
          title={tr("Hakuna zana bado", "No tools yet")}
          hint={tr("Ongeza Canva, CapCut au Google Sheets ili uziambatishe kwenye masomo.", "Add Canva, CapCut or Google Sheets so you can attach them to lessons.")}
        />
      ) : (
        <ul className="divide-y rounded-2xl border bg-white">
          {tools.data.map((t) => (
            <li key={t.id} className="flex items-center gap-3 px-4 py-3">
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{t.name}</span>
                <a href={t.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 truncate text-sm text-muted-foreground hover:text-primary">
                  <span className="truncate">{t.url}</span> <ExternalLink className="size-3.5 shrink-0" />
                </a>
              </span>
              <Button variant="ghost" size="icon-lg" aria-label={tr(`Hariri ${t.name}`, `Edit ${t.name}`)} onClick={() => setDialog({ tool: t })}>
                <Pencil />
              </Button>
              <Confirm
                trigger={
                  <Button variant="ghost" size="icon-lg" aria-label={tr(`Futa ${t.name}`, `Delete ${t.name}`)}>
                    <Trash2 />
                  </Button>
                }
                title={tr("Futa zana hii?", "Delete this tool?")}
                description={tr(`"${t.name}" itaondolewa kwenye orodha.`, `"${t.name}" will be removed from the list.`)}
                action={tr("Futa zana", "Delete tool")}
                destructive
                onConfirm={() => remove(t)}
              />
            </li>
          ))}
        </ul>
      )}
      {dialog && <ToolDialog key={dialog.tool?.id ?? "new"} tool={dialog.tool} onClose={() => setDialog(null)} onSaved={refresh} />}
    </Page>
  );
}
