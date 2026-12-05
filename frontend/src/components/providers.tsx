"use client";

import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiError } from "@/lib/api";
import { ActivityBar } from "@/components/activity-bar";
import { AuthProvider } from "@/lib/auth";
import { LangProvider } from "@/lib/i18n";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Toaster } from "@/components/ui/sonner";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: (count, error) =>
              !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
          },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <AuthProvider>
        <ActivityBar />
        <TooltipProvider delayDuration={200}>
          <LangProvider>{children}</LangProvider>
        </TooltipProvider>
        <Toaster theme="light" position="top-center" richColors />
      </AuthProvider>
    </QueryClientProvider>
  );
}
