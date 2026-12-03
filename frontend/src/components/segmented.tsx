"use client";

import { cn } from "@/lib/utils";

/** The one filter control used across the app: a row of options where exactly one is pressed. */
export function Segmented<T extends string>({
  label,
  value,
  onChange,
  options,
  className,
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn("flex w-fit max-w-full overflow-x-auto rounded-xl border border-input bg-white p-1", className)}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "min-h-10 shrink-0 rounded-lg px-3.5 py-1.5 text-sm font-medium",
            value === o.value ? "bg-usiku text-white" : "text-muted-foreground hover:text-usiku",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
