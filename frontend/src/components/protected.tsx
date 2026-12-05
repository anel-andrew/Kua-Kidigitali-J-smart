"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { homeFor, useAuth } from "@/lib/auth";
import type { UserRole } from "@/lib/types";
import { Skeleton } from "@/components/ui/skeleton";

/** Client-side routing only. The backend enforces role and ownership on every request. */
export function Protected({ roles, children }: { roles?: UserRole[]; children: React.ReactNode }) {
  const { user, ready, signingOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const allowed = user && (!roles || roles.includes(user.role));

  useEffect(() => {
    // While signing out the header is already taking the user home; do not race it to the login page.
    if (!ready || signingOut) return;
    // Keep the query string too, so a link to one unit of a course survives the login.
    if (!user) router.replace(`/ingia?next=${encodeURIComponent(pathname + window.location.search)}`);
    else if (!allowed) router.replace(homeFor(user));
  }, [ready, signingOut, user, allowed, router, pathname]);

  if (!ready || !allowed) {
    return (
      <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-10 sm:px-6" aria-busy="true">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  return <>{children}</>;
}
