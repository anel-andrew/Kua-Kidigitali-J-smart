"use client";

import { tr } from "@/lib/i18n";
import { Photo } from "@/components/photo";

/** The home page picture: a trader at her stall in Bagamoyo, on her phone. */
export function HeroPhoto() {
  return (
    <div className="aspect-[5/3] min-w-0 overflow-hidden rounded-3xl shadow-[0_30px_60px_-25px_rgba(22,38,126,0.55)]">
      <Photo
        src="/images/hero-trader.jpg"
        alt={tr(
          "Mfanyabiashara akitumia simu yake kwenye kibanda chake cha nguo, Bagamoyo",
          "A trader using her phone at her clothing stall in Bagamoyo",
        )}
      />
    </div>
  );
}
