"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, Wrench } from "@/components/icons";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import type { Tool } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

/** The external tools attached to one unit, with a picker over the shared tool list. */
export function UnitTools({ unitId }: { unitId: string }) {
  const queryClient = useQueryClient();
  const attached = useApi<Tool[]>(`/units/${unitId}/tools`);
  const all = useApi<Tool[]>("/tools");
  const ids = attached.data?.map((t) => t.id) ?? [];

  const [saving, setSaving] = useState(false);

  async function toggle(tool: Tool) {
    // One change at a time: a second click would be built from the list before the first landed.
    if (saving) return;
    setSaving(true);
    const next = ids.includes(tool.id) ? ids.filter((i) => i !== tool.id) : [...ids, tool.id];
    try {
      await api<Tool[]>(`/units/${unitId}/tools`, { method: "PUT", body: { tool_ids: next } });
      queryClient.invalidateQueries({ queryKey: [`/units/${unitId}/tools`] });
      toast.success(
        ids.includes(tool.id)
          ? tr(`${tool.name} imeondolewa kwenye sehemu.`, `${tool.name} removed from the unit.`)
          : tr(`${tool.name} imeongezwa kwenye sehemu.`, `${tool.name} added to the unit.`),
      );
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 border-t pt-3">
      <span className="text-sm font-medium">{tr("Zana:", "Tools:")}</span>
      {attached.data?.length ? (
        attached.data.map((t) => (
          <span key={t.id} className="rounded-full border px-3 py-1 text-sm">
            {t.name}
          </span>
        ))
      ) : (
        <span className="text-sm text-muted-foreground">{tr("hakuna", "none")}</span>
      )}
      <Popover>
        <PopoverTrigger asChild>
          <Button variant="ghost" className="h-9 px-3">
            <Wrench /> {tr("Chagua zana", "Choose tools")}
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" className="w-72 p-2">
          {!all.data?.length ? (
            <p className="px-2 py-3 text-sm text-muted-foreground">{tr("Hakuna zana kwenye orodha bado.", "There are no tools in the list yet.")}</p>
          ) : (
            <ul>
              {all.data.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => toggle(t)}
                    aria-pressed={ids.includes(t.id)}
                    disabled={saving || attached.isFetching}
                    className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-sm hover:bg-muted"
                  >
                    <span className="grid size-4 place-items-center rounded border border-input">
                      {ids.includes(t.id) && <Check className="size-3 text-primary" strokeWidth={3} />}
                    </span>
                    {t.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Link href="/studio/zana" className="mt-1 block border-t px-2 pt-2 text-sm font-semibold text-primary hover:underline">
            {tr("Simamia orodha ya zana", "Manage the tool list")}
          </Link>
        </PopoverContent>
      </Popover>
    </div>
  );
}
