"use client";

import { tr } from "@/lib/i18n";
import { Photo } from "@/components/photo";

/** The home page picture: entrepreneurs creating digital content in their clothing shop. */
export function HeroPhoto() {
  return (
    <div className="aspect-[5/3] min-w-0 overflow-hidden rounded-3xl shadow-[0_30px_60px_-25px_rgba(22,38,126,0.55)]">
      <Photo
        src="/images/hero-trader.jpg"
        alt={tr(
          "Wajasiriamali wawili wenye furaha wakitumia simu zao na taa ya kurekodia kwenye duka lao la nguo",
          "Two smiling entrepreneurs using their phones with a ring light in their clothing shop",
        )}
      />
    </div>
  );
}
