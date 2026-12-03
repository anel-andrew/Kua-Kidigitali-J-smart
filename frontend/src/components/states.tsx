"use client";

import { useEffect } from "react";
import { CircleAlert } from "@/components/icons";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

/** Names the browser tab after the screen, so tabs, history and bookmarks say where you are. */
export function usePageTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} | Kua Kidijitali` : "Kua Kidijitali";
  }, [title]);
}

export function PageHeader({
  title,
  lead,
  children,
}: {
  title: string;
  lead?: string;
  children?: React.ReactNode;
}) {
  usePageTitle(title);
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-8">
      <div>
        <h1 className="text-3xl font-extrabold text-usiku sm:text-4xl">{title}</h1>
        {lead && <p className="mt-2 max-w-2xl text-muted-foreground">{lead}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-6xl px-4 py-10 sm:px-6", className)}>{children}</div>;
}

export function Empty({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-input bg-muted/50 px-6 py-12 text-center">
      <p className="font-heading text-lg font-bold text-usiku">{title}</p>
      {hint && <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">{hint}</p>}
      {children && <div className="mt-5 flex justify-center gap-2">{children}</div>}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
    >
      <CircleAlert className="size-4 shrink-0 text-destructive" />
      <span className="flex-1">{errorText(error)}</span>
      {retry && (
        <Button size="lg" variant="outline" onClick={retry}>
          {tr("Jaribu tena", "Try again")}
        </Button>
      )}
    </div>
  );
}

export function FieldError({ message, id }: { message?: string; id?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-1 text-sm font-medium text-destructive">
      {message}
    </p>
  );
}
