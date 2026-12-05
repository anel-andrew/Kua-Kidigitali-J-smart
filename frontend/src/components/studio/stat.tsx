import { tr } from "@/lib/i18n";
import { VERSION_STATUS } from "@/lib/sw";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

export function StatusBadge({ status }: { status: keyof typeof VERSION_STATUS }) {
  return (
    <Badge
      variant="outline"
      className={cn(
        status === "published" && "border-success/40 bg-success/5 text-success",
        status === "draft" && "border-warning/40 bg-warning/5 text-warning",
      )}
    >
      {VERSION_STATUS[status]}
    </Badge>
  );
}


export function Stat({
  label,
  value,
  note,
  className,
}: {
  label: string;
  value: string | number;
  note?: string;
  className?: string;
}) {
  return (
    <div className={cn("rounded-2xl border bg-white p-5", className)}>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 font-heading text-3xl font-extrabold text-usiku">{value}</p>
      {note && <p className="mt-1 text-sm text-muted-foreground">{note}</p>}
    </div>
  );
}

/** Daily counts as columns. Each column is focusable and names its own value, so no hover is needed to read it. */
export function TrendBars({ points, unit }: { points: { date: string; value: number }[]; unit: string }) {
  const max = Math.max(1, ...points.map((p) => p.value));
  const total = points.reduce((s, p) => s + p.value, 0);
  const label = (iso: string) => {
    const d = new Date(iso);
    return `${d.getDate()}/${d.getMonth() + 1}`;
  };
  if (points.length === 0) return <p className="text-sm text-muted-foreground">{tr("Hakuna takwimu za kipindi hiki bado.", "No data for this period yet.")}</p>;
  return (
    <figure>
      <div className="flex h-40 items-end gap-[3px]" role="list" aria-label={tr(`${unit} kwa siku, jumla ${total}`, `${unit} per day, total ${total}`)}>
        {points.map((p) => (
          <div
            key={p.date}
            role="listitem"
            tabIndex={0}
            aria-label={`${label(p.date)}: ${p.value}`}
            className="group relative flex h-full flex-1 items-end outline-none"
          >
            <div
              className={cn(
                "w-full rounded-t-sm transition-colors group-hover:bg-usiku group-focus-visible:bg-usiku",
                p.value ? "bg-primary" : "bg-border",
              )}
              style={{ height: p.value ? `${Math.max(6, (p.value / max) * 100)}%` : "3px" }}
            />
            <span className="pointer-events-none absolute -top-7 left-1/2 hidden -translate-x-1/2 rounded-md bg-usiku px-2 py-0.5 text-xs whitespace-nowrap text-white group-hover:block group-focus-visible:block">
              {label(p.date)}: {p.value}
            </span>
          </div>
        ))}
      </div>
      <figcaption className="mt-2 flex justify-between text-xs text-muted-foreground">
        <span>{label(points[0].date)}</span>
        <span>{label(points[points.length - 1].date)}</span>
      </figcaption>
    </figure>
  );
}
