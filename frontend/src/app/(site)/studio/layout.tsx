"use client";

import { Protected } from "@/components/protected";

export default function StudioLayout({ children }: { children: React.ReactNode }) {
  return <Protected roles={["super_admin", "tutor"]}>{children}</Protected>;
}
