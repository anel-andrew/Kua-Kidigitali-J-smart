"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Bell } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { tr } from "@/lib/i18n";
import { useApi } from "@/lib/hooks";
import { ago } from "@/lib/sw";
import type { Notification, Paged } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

/** Backend target paths name API resources; map them to the screens that show those resources. */
function screenFor(path: string | null, staff: boolean): string | null {
  if (!path) return null;
  const version = path.match(/^\/versions\/([\w-]+)/);
  if (version) return staff ? `/studio/kozi/${version[1]}` : `/kozi/${version[1]}`;
  if (path.startsWith("/submissions/")) return staff ? "/studio/mapitio" : "/kazi";
  return null;
}

export function NotificationBell() {
  const { isStaff } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data, isPending, isError, refetch } = useApi<Paged<Notification>>("/notifications", { page_size: 15 }, { refetchInterval: 60_000 });
  const [shown, setShown] = useState(false);
  const unread = data?.items.filter((n) => !n.read_at).length ?? 0;

  async function open(n: Notification) {
    if (!n.read_at) {
      await api(`/notifications/${n.id}`, { method: "PATCH", body: { read: true } }).catch(() => {});
      queryClient.invalidateQueries({ queryKey: ["/notifications"] });
    }
    const target = screenFor(n.target_path, isStaff);
    setShown(false);
    if (target) router.push(target);
  }

  return (
    <Popover open={shown} onOpenChange={setShown}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon-lg" className="relative" aria-label={tr(`Arifa, ${unread} hazijasomwa`, `Notifications, ${unread} unread`)}>
          <Bell className="size-5" />
          {unread > 0 && (
            <span className="absolute top-0.5 right-0.5 grid min-w-4.5 place-items-center rounded-full bg-primary px-1 text-[11px] leading-4.5 font-bold text-white">
              {unread}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-88 p-0">
        <p className="border-b px-4 py-3 font-heading font-bold text-usiku">{tr("Arifa", "Notifications")}</p>
        {isError ? (
          <div className="p-3">
            <ErrorState error={null} retry={() => refetch()} />
          </div>
        ) : isPending ? (
          <div className="space-y-2 p-4" aria-busy="true">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : !data?.items.length ? (
          <p className="px-4 py-8 text-center text-sm text-muted-foreground">
            {tr(
              "Hakuna arifa bado. Alama na mrejesho wako vitaonekana hapa.",
              "No notifications yet. Your grades and feedback will appear here.",
            )}
          </p>
        ) : (
          <ul className="max-h-96 overflow-y-auto">
            {data.items.map((n) => (
              <li key={n.id} className="border-b last:border-0">
                <button
                  onClick={() => open(n)}
                  className={cn(
                    "flex w-full gap-3 px-4 py-3 text-left hover:bg-muted",
                    !n.read_at && "bg-anga",
                  )}
                >
                  <span
                    className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-primary")}
                  />
                  {!n.read_at && <span className="sr-only">{tr("Haijasomwa:", "Unread:")}</span>}
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{n.title}</span>
                    <span className="block text-sm text-muted-foreground">{n.message}</span>
                    <span className="mt-1 block text-xs text-muted-foreground">{ago(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
