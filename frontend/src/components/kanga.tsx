import { tr } from "@/lib/i18n";
import { METHALI } from "@/lib/sw";
import { cn } from "@/lib/utils";

// A kanga is printed in three parts: the pindo (border), the mji (central field) and the jina
// (a saying in a band). Every course without a thumbnail gets its own cloth, drawn from its ID,
// so the catalogue never shows a grey placeholder.

function hash(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

const PALETTES = [
  { ground: "#0866D9", ink: "#FFFFFF", border: "#16267E", motif: "#EFF6FF" },
  { ground: "#16267E", ink: "#FFFFFF", border: "#0866D9", motif: "#7AA9EA" },
  { ground: "#EFF6FF", ink: "#16267E", border: "#0866D9", motif: "#4338CA" },
  { ground: "#4338CA", ink: "#FFFFFF", border: "#16267E", motif: "#B9D2F5" },
  { ground: "#FFFFFF", ink: "#16267E", border: "#16267E", motif: "#0866D9" },
];

function Motif({ kind, color, ground }: { kind: number; color: string; ground: string }) {
  switch (kind) {
    case 0: // mbegu: seeds
      return <circle cx="12" cy="12" r="4.5" fill={color} />;
    case 1: // almasi: diamonds
      return <path d="M12 3 21 12 12 21 3 12Z" fill={color} />;
    case 2: // mawimbi: waves
      return <path d="M0 12q6-10 12 0t12 0" fill="none" stroke={color} strokeWidth="3" />;
    case 3: // jua: suns
      return (
        <>
          <circle cx="12" cy="12" r="8" fill={color} />
          <circle cx="12" cy="12" r="4" fill={ground} />
        </>
      );
    case 4: // mshale: chevrons
      return <path d="M2 16 12 6l10 10" fill="none" stroke={color} strokeWidth="3.5" />;
    default: // msalaba: crosses
      return <path d="M12 4v16M4 12h16" stroke={color} strokeWidth="4" />;
  }
}

export function Kanga({
  seed,
  saying,
  className,
  showSaying = true,
}: {
  seed: string;
  saying?: string;
  className?: string;
  showSaying?: boolean;
}) {
  const h = hash(seed);
  const palette = PALETTES[h % PALETTES.length];
  const field = (h >>> 3) % 6;
  const border = ((h >>> 7) % 5) + (((h >>> 7) % 5) >= field ? 1 : 0);
  const text = saying ?? METHALI[(h >>> 11) % METHALI.length];
  const id = `k${h.toString(36)}`;

  return (
    <svg
      viewBox="0 0 400 240"
      preserveAspectRatio="xMidYMid slice"
      role="img"
      aria-label={tr(`Kanga yenye jina: ${text}`, `Kanga cloth with the saying: ${text}`)}
      className={cn("block h-full w-full", className)}
    >
      <defs>
        <pattern id={`${id}f`} width="24" height="24" patternUnits="userSpaceOnUse">
          <Motif kind={field} color={palette.motif} ground={palette.ground} />
        </pattern>
        <pattern id={`${id}b`} width="24" height="24" patternUnits="userSpaceOnUse">
          <Motif kind={border % 6} color={palette.ground === "#FFFFFF" ? "#FFFFFF" : palette.ground} ground={palette.border} />
        </pattern>
      </defs>
      <rect width="400" height="240" fill={palette.border} />
      <rect width="400" height="240" fill={`url(#${id}b)`} opacity="0.9" />
      <rect x="28" y="28" width="344" height="184" fill={palette.ground} />
      <rect x="28" y="28" width="344" height="184" fill={`url(#${id}f)`} opacity="0.55" />
      <rect x="28" y="28" width="344" height="184" fill="none" stroke={palette.ink} strokeWidth="2" opacity="0.5" />
      {showSaying && (
        <>
          <rect x="52" y="150" width="296" height="40" fill="#FFFFFF" stroke="#16267E" strokeWidth="2" />
          <text
            x="200"
            y="176"
            textAnchor="middle"
            className="jina"
            fontSize="15"
            fill="#16267E"
            textLength={text.length > 26 ? 272 : undefined}
            lengthAdjust="spacingAndGlyphs"
          >
            {text.toUpperCase()}
          </text>
        </>
      )}
    </svg>
  );
}
