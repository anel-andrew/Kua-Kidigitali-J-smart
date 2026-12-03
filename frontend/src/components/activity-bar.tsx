"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { activity } from "@/lib/api";
import { tr } from "@/lib/i18n";

/**
 * A thin bar at the top of every page while any request is in flight. It waits a moment before
 * showing so fast requests do not flicker, and the page's own skeletons still mark what is loading.
 */
export function ActivityBar() {
  const busy = useSyncExternalStore(activity.subscribe, activity.busy, () => false);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setVisible(busy), busy ? 200 : 0);
    return () => clearTimeout(timer);
  }, [busy]);

  if (!visible) return null;
  return (
    <div role="progressbar" aria-label={tr("Inapakia", "Loading")} className="fixed inset-x-0 top-0 z-[100] h-[3px] overflow-hidden bg-primary/15">
      <div className="activity-bar h-full w-1/3 bg-primary" />
    </div>
  );
}
