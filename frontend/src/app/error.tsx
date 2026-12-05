"use client";

import { useEffect } from "react";
import { tr } from "@/lib/i18n";

/** Shown when a screen crashes while rendering. Request failures are handled inline by each screen. */
export default function ErrorScreen({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto flex min-h-[70vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <h1 className="text-3xl font-extrabold text-usiku">{tr("Ukurasa huu umekwama", "This page hit a problem")}</h1>
      <p className="mt-3 text-muted-foreground">
        {tr(
          "Kazi yako iliyohifadhiwa iko salama. Jaribu tena; tatizo likiendelea, pakia upya ukurasa au rudi mwanzo.",
          "Your saved work is safe. Try again; if it keeps happening, reload the page or go back to the start.",
        )}
      </p>
      <div className="mt-6 flex gap-3">
        <button onClick={() => retry()} className="rounded-xl bg-primary px-5 py-3 font-semibold text-white">
          {tr("Jaribu tena", "Try again")}
        </button>
        {/* A full page load on purpose: it resets whatever state caused the crash. */}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a href="/" className="rounded-xl border border-input px-5 py-3 font-semibold text-usiku">
          {tr("Rudi mwanzo", "Go to the start")}
        </a>
      </div>
    </main>
  );
}
