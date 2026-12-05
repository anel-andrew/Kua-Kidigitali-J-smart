"use client";

import Link from "next/link";
import { tr } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** The official JSmart DigiTech symbol, cut from the logo on the company's YouTube channel. */
export function LogoMark({ className }: { className?: string }) {
  return (
    // A small static asset; next/image would add nothing here.
    // eslint-disable-next-line @next/next/no-img-element
    <img src="/images/jsmart-mark.png" alt="" width={36} height={36} className={cn("size-9 rounded-lg", className)} />
  );
}

/** `compact` hides the wordmark on very narrow phones, where the signed-in header has no room for it. */
export function Logo({ className, light = false, compact = false }: { className?: string; light?: boolean; compact?: boolean }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2.5", className)} aria-label={tr("Kua Kidijitali, mwanzo", "Kua Kidijitali, home")}>
      <LogoMark />
      <span
        className={cn(
          "font-heading text-lg leading-none font-extrabold tracking-tight",
          compact && "max-[419px]:hidden",
          light ? "text-white" : "text-usiku",
        )}
      >
        Kua Kidijitali
      </span>
    </Link>
  );
}
