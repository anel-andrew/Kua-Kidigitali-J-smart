"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { Check } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { safeNext } from "@/lib/safe-next";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import type { Paged, User, VersionSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Protected } from "@/components/protected";
import { Page, usePageTitle } from "@/components/states";
import { Button } from "@/components/ui/button";

// Interests are matched against course tags, so they are stored as the tags tutors use.
const STARTING_POINTS = ["digital marketing", "graphic design", "mauzo", "matangazo", "fedha", "wazo la biashara"];

function Welcome() {
  usePageTitle(tr("Karibu", "Welcome"));
  const { user, setUser } = useAuth();
  const router = useRouter();
  const next = useSearchParams().get("next");
  const target = safeNext(next) ?? "/jifunze";
  const catalogue = useApi<Paged<VersionSummary>>("/courses", { page_size: 50 });
  const [picked, setPicked] = useState<string[]>(user?.interests ?? []);
  const [busy, setBusy] = useState(false);
  const options = Array.from(
    new Set([...STARTING_POINTS, ...(catalogue.data?.items.flatMap((v) => v.tags) ?? []), ...picked]),
  );

  async function save() {
    setBusy(true);
    try {
      setUser(await api<User>("/me", { method: "PATCH", body: { interests: picked } }));
      toast.success(tr("Mambo unayopenda yamehifadhiwa.", "Your interests are saved."));
      router.replace(target);
    } catch (e) {
      toast.error(errorText(e));
      setBusy(false);
    }
  }

  return (
    <Page className="max-w-2xl py-16">
      <h1 className="text-4xl font-extrabold text-usiku">
        {tr(`Karibu, ${user?.name.split(" ")[0] ?? ""}`, `Welcome, ${user?.name.split(" ")[0] ?? ""}`)}
      </h1>
      <p className="mt-3 text-lg text-muted-foreground">
        {tr(
          "Unapenda kujifunza nini? Tutakuwekea kozi zinazokufaa juu kwenye dashibodi yako. Bado utaweza kuona kozi zote.",
          "What would you like to learn? We'll put matching courses first on your dashboard. You can still browse every course.",
        )}
      </p>
      <div role="group" aria-label={tr("Mambo unayopenda", "Your interests")} className="mt-8 flex flex-wrap gap-2.5">
        {options.map((o) => {
          const on = picked.includes(o);
          return (
            <button
              key={o}
              aria-pressed={on}
              onClick={() => setPicked(on ? picked.filter((p) => p !== o) : [...picked, o])}
              className={cn(
                "flex items-center gap-1.5 rounded-full border-2 px-4 py-2 font-medium",
                on ? "border-usiku bg-usiku text-white" : "border-input hover:border-primary",
              )}
            >
              {on && <Check className="size-4" strokeWidth={3} />} {o}
            </button>
          );
        })}
      </div>
      <div className="mt-10 flex flex-wrap items-center gap-4">
        <Button className="h-12 rounded-xl px-6 text-base" loading={busy} disabled={busy || picked.length === 0} onClick={save}>
          {busy ? tr("Inahifadhi...", "Saving...") : tr("Hifadhi na uendelee", "Save and continue")}
        </Button>
        <button className="min-h-10 px-2 text-sm font-semibold text-muted-foreground hover:text-primary" onClick={() => router.replace(target)}>
          {tr("Ruka kwa sasa", "Skip for now")}
        </button>
      </div>
    </Page>
  );
}

export default function WelcomePage() {
  return (
    <Protected roles={["learner"]}>
      <Suspense>
        <Welcome />
      </Suspense>
    </Protected>
  );
}
