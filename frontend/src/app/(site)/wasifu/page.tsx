"use client";

import { useState } from "react";
import { toast } from "sonner";
import { X } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { tr } from "@/lib/i18n";
import { ROLE, date, errorText } from "@/lib/sw";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Protected } from "@/components/protected";
import { Page, PageHeader } from "@/components/states";
import { FieldError } from "@/components/states";
import { clearOnInput, focusFirstInvalid, problems, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SUGGESTED = ["mauzo", "whatsapp", "instagram", "malipo", "matangazo", "fedha", "picha", "wanaoanza"];

function Profile() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user!.name);
  const [interests, setInterests] = useState<string[]>(user!.interests);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const dirty = name.trim() !== user!.name || interests.join("|") !== user!.interests.join("|");

  const add = (value: string) => {
    const tag = value.trim().toLowerCase();
    if (tag && !interests.includes(tag)) setInterests([...interests, tag]);
    setDraft("");
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      name: [required(name)],
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    setBusy(true);
    try {
      const updated = await api<User>("/me", { method: "PATCH", body: { name: name.trim(), interests } });
      setUser(updated);
      setInterests(updated.interests);
      toast.success(tr("Wasifu umehifadhiwa.", "Profile saved."));
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page className="max-w-2xl">
      <PageHeader title={tr("Wasifu wangu", "My profile")} />
      <form onSubmit={save} onInput={clearOnInput(setErrors)} className="space-y-6" noValidate>
        <div>
          <Label htmlFor="name">{tr("Jina", "Name")}</Label>
          <Input id="name" data-field="name" aria-invalid={!!errors.name} aria-describedby="name-error" className="mt-1.5 h-11" value={name} onChange={(e) => setName(e.target.value)}  />
<FieldError id="name-error" message={errors.name} />
        </div>
        <dl className="grid grid-cols-2 gap-4 rounded-xl bg-muted p-4 text-sm">
          <div>
            <dt className="text-muted-foreground">{tr("Barua pepe", "Email")}</dt>
            <dd className="font-medium break-all">{user!.email}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">{tr("Aina ya akaunti", "Account type")}</dt>
            <dd className="font-medium">
              {ROLE[user!.role]}, {tr("tangu", "since")} {date(user!.created_at)}
            </dd>
          </div>
        </dl>
        {user!.role === "learner" && (
          <div>
            <Label htmlFor="interest">{tr("Mambo unayopenda kujifunza", "Topics you want to learn about")}</Label>
            <p className="mt-1 text-sm text-muted-foreground">
              {tr("Tunayatumia kukupendekezea kozi.", "We use these to recommend courses to you.")}
            </p>
            {interests.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2">
                {interests.map((t) => (
                  <li key={t} className="flex items-center gap-1 rounded-full bg-usiku py-1 pr-1.5 pl-3 text-sm text-white">
                    {t}
                    <button
                      type="button"
                      aria-label={tr(`Ondoa ${t}`, `Remove ${t}`)}
                      onClick={() => setInterests(interests.filter((x) => x !== t))}
                      className="grid size-8 place-items-center rounded-full hover:bg-white/20"
                    >
                      <X className="size-3" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3 flex gap-2">
              <Input
                id="interest"
                className="h-11"
                value={draft}
                placeholder={tr("Mfano: tiktok", "Example: tiktok")}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    add(draft);
                  }
                }}
              />
              <Button type="button" variant="outline" className="h-11" onClick={() => add(draft)} disabled={!draft.trim()}>
                {tr("Ongeza", "Add")}
              </Button>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGGESTED.filter((s) => !interests.includes(s)).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => add(s)}
                  className={cn("rounded-full border border-dashed border-input px-3 py-1 text-sm text-muted-foreground hover:border-primary hover:text-primary")}
                >
                  + {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <Button type="submit" className="h-11 px-6" loading={busy} disabled={busy || !dirty}>
          {busy ? tr("Inahifadhi...", "Saving...") : tr("Hifadhi mabadiliko", "Save changes")}
        </Button>
      </form>
    </Page>
  );
}

export default function ProfilePage() {
  return (
    <Protected>
      <Profile />
    </Protected>
  );
}
