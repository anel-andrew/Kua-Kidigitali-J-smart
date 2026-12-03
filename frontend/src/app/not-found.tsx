"use client";

import Link from "next/link";
import { tr } from "@/lib/i18n";
import { Photo } from "@/components/photo";
import { usePageTitle } from "@/components/states";

export default function NotFound() {
  usePageTitle(tr("Ukurasa haupo", "Page not found"));
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-4 text-center">
      <div className="aspect-[5/3] w-full overflow-hidden rounded-3xl">
        <Photo src="/images/not-found.jpg" alt="" />
      </div>
      <h1 className="mt-8 text-3xl font-extrabold text-usiku">{tr("Ukurasa huu haupo", "This page does not exist")}</h1>
      <p className="mt-2 text-muted-foreground">
        {tr(
          "Huenda kiungo kimebadilika au kozi imeondolewa.",
          "The link may have changed or the course may have been removed.",
        )}
      </p>
      <Link href="/" className="mt-6 rounded-xl bg-primary px-5 py-3 font-semibold text-white">
        {tr("Rudi mwanzo", "Back to home")}
      </Link>
    </main>
  );
}
