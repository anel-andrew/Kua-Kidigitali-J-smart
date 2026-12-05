"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { RESOURCE, errorText, fieldErrors } from "@/lib/sw";
import type { Resource, ResourceType } from "@/lib/types";
import { FieldError } from "@/components/states";
import { Upload } from "@/components/studio/upload";
import { clearOnInput, focusFirstInvalid, problems, httpsUrl, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

const TYPES: ResourceType[] = ["text", "youtube", "video_upload", "pdf", "drive"];

export function ResourceDialog({
  unitId,
  resource,
  open,
  onOpenChange,
  onSaved,
}: {
  unitId: string;
  resource?: Resource;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [type, setType] = useState<ResourceType>(resource?.type ?? "text");
  const [title, setTitle] = useState(resource?.title ?? "");
  const [text, setText] = useState(resource?.text ?? "");
  const [url, setUrl] = useState(resource?.url ?? "");
  const [fileId, setFileId] = useState(resource?.file_id ?? null);
  const [transcript, setTranscript] = useState(resource?.transcript ?? "");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const isFile = type === "pdf" || type === "video_upload";
  const isLink = type === "youtube" || type === "drive";
  const isVideo = type === "youtube" || type === "video_upload";

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      title: [required(title)],
      ...(type === "text" ? { text: [required(text)] } : {}),
      ...(isLink ? { url: [required(url), httpsUrl(url)] } : {}),
      ...(isFile ? { file_id: [fileId ? undefined : tr("Pakia faili kwanza.", "Upload a file first.")] } : {}),
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    setBusy(true);
    setErrors({});
    // Only the fields that belong to this type are sent; the API rejects the others.
    const body: Record<string, unknown> = { title: title.trim() };
    if (type === "text") body.text = text;
    if (isLink) body.url = url.trim();
    if (isFile) body.file_id = fileId;
    if (isVideo) body.transcript = transcript.trim() || null;
    try {
      if (resource) await api(`/resources/${resource.id}`, { method: "PATCH", body });
      else await api(`/units/${unitId}/resources`, { method: "POST", body: { ...body, type } });
      toast.success(resource ? tr("Somo limehifadhiwa.", "Lesson saved.") : tr("Somo limeongezwa.", "Lesson added."));
      onSaved();
      onOpenChange(false);
    } catch (err) {
      setErrors(fieldErrors(err));
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{resource ? tr("Hariri somo", "Edit lesson") : tr("Ongeza somo", "Add lesson")}</DialogTitle>
          <DialogDescription>
            {tr(
              "Msaidizi wa AI hujifunza kutoka kwenye masomo ya maandishi na maandishi ya video.",
              "The AI tutor learns from text lessons and video transcripts.",
            )}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={save} onInput={clearOnInput(setErrors)} className="space-y-4" noValidate>
          {!resource && (
            <div>
              <Label htmlFor="r-type">{tr("Aina ya somo", "Lesson type")}</Label>
              <Select value={type} onValueChange={(v) => setType(v as ResourceType)}>
                <SelectTrigger id="r-type" className="mt-1.5 h-11 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TYPES.map((t) => (
                    <SelectItem key={t} value={t}>
                      {RESOURCE[t]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          <div>
            <Label htmlFor="r-title">{tr("Kichwa cha somo", "Lesson title")}</Label>
            <Input id="r-title" data-field="title" aria-invalid={!!errors.title} aria-describedby="r-title-error" className="mt-1.5 h-11" value={title} onChange={(e) => setTitle(e.target.value)}  />
            <FieldError id="r-title-error" message={errors.title} />
          </div>
          {type === "text" && (
            <div>
              <Label htmlFor="r-text">{tr("Maandishi ya somo", "Lesson text")}</Label>
              <Textarea id="r-text" data-field="text" aria-invalid={!!errors.text} aria-describedby="r-text-error" rows={12} className="mt-1.5" value={text} onChange={(e) => setText(e.target.value)} />
              <FieldError id="r-text-error" message={errors.text} />
            </div>
          )}
          {isLink && (
            <div>
              <Label htmlFor="r-url">{type === "youtube" ? tr("Kiungo cha YouTube", "YouTube link") : tr("Kiungo cha Google Drive", "Google Drive link")}</Label>
              <Input
                id="r-url" data-field="url" aria-invalid={!!errors.url} aria-describedby="r-url-error"
                type="url"
                className="mt-1.5 h-11"
                placeholder={type === "youtube" ? "https://www.youtube.com/watch?v=..." : "https://drive.google.com/file/d/..."}
                value={url}
                onChange={(e) => setUrl(e.target.value)}
              />
              <FieldError id="r-url-error" message={errors.url} />
            </div>
          )}
          {isFile && (
            <div>
              <Upload
                purpose="resource"
                accept={type === "pdf" ? "application/pdf" : "video/mp4,video/webm"}
                label={type === "pdf" ? tr("Chagua PDF", "Choose a PDF") : tr("Chagua video (MP4 au WebM, hadi MB 500)", "Choose a video (MP4 or WebM, up to 500 MB)")}
                current={fileId ? tr("Faili lililopo litabaki", "The existing file will be kept") : null}
                onUploaded={(f) => setFileId(f.id)}
              />
              <FieldError message={errors.file_id} />
            </div>
          )}
          {isVideo && (
            <div>
              <Label htmlFor="r-transcript">{tr("Maandishi ya video (si lazima)", "Video transcript (optional)")}</Label>
              <Textarea id="r-transcript" rows={5} className="mt-1.5" value={transcript} onChange={(e) => setTranscript(e.target.value)} />
              <p className="mt-1 text-sm text-muted-foreground">
                {tr(
                  "Yanamsaidia mwanafunzi asiye na data ya kutosha, na yanamwezesha msaidizi wa AI kujibu kuhusu video hii.",
                  "It helps learners who are short on data, and lets the AI tutor answer questions about this video.",
                )}
              </p>
            </div>
          )}
          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              {busy ? tr("Inahifadhi...", "Saving...") : resource ? tr("Hifadhi somo", "Save lesson") : tr("Ongeza somo", "Add lesson")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
