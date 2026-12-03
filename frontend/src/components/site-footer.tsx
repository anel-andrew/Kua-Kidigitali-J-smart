"use client";

import Link from "next/link";
import { tr } from "@/lib/i18n";
import { Logo } from "@/components/logo";

export function SiteFooter() {
  return (
    <footer className="mt-auto bg-usiku text-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-start justify-between gap-8 px-4 py-10 sm:px-6">
        <div className="max-w-sm">
          <Logo light />
          <p className="mt-3 text-sm text-white/75">
            {tr(
              "Ujuzi wa kidijitali na AI kwa wajasiriamali wa Tanzania, kwa Kiswahili. Zao la Jsmart Digitech na Visionary Youth Organization.",
              "Digital and AI skills for Tanzanian entrepreneurs, taught in Swahili. By Jsmart Digitech and Visionary Youth Organization.",
            )}
          </p>
        </div>
        <a
          href="https://www.youtube.com/@jsmartdigitech"
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-3 rounded-2xl border border-white/20 p-2 pr-4 text-sm hover:border-white/50"
        >
          {/* The official JSmart DigiTech mark, as published on its YouTube channel. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/images/jsmart-digitech.jpg" alt="JSmart DigiTech" width={56} height={56} className="size-14 rounded-xl" />
          <span>
            <span className="block font-semibold">JSmart DigiTech</span>
            <span className="block text-white/75">{tr("Tufuatilie YouTube", "Follow us on YouTube")}</span>
          </span>
        </a>
        <nav aria-label={tr("Viungo vya chini", "Footer links")} className="flex gap-10 text-sm">
          <ul className="space-y-2">
            <li><Link className="hover:underline" href="/kozi">{tr("Kozi zote", "All courses")}</Link></li>
            <li><Link className="hover:underline" href="/msaidizi">Kua AI Mentor</Link></li>
          </ul>
          <ul className="space-y-2">
            <li><Link className="hover:underline" href="/kuhusu">{tr("Kuhusu jukwaa", "About the platform")}</Link></li>
            <li><Link className="hover:underline" href="/kuhusu#timu">{tr("Timu yetu", "Our team")}</Link></li>
          </ul>
        </nav>
      </div>
    </footer>
  );
}
