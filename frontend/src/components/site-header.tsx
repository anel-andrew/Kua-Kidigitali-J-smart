"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Menu, UserRound } from "@/components/icons";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth";
import { tr, useLang } from "@/lib/i18n";
import { ROLE, initials } from "@/lib/sw";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Logo } from "@/components/logo";
import { NotificationBell } from "@/components/notification-bell";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

function linksFor(user: User | null): { href: string; label: string }[] {
  if (!user) {
    return [
      { href: "/kozi", label: tr("Kozi", "Courses") },
      { href: "/kuhusu", label: tr("Kuhusu", "About") },
    ];
  }
  if (user.role === "learner") {
    return [
      { href: "/jifunze", label: tr("Ninajifunza", "My learning") },
      { href: "/kozi", label: tr("Kozi", "Courses") },
      { href: "/tathmini", label: tr("Tathmini", "Assessments") },
      { href: "/alama", label: tr("Alama", "Grades") },
      { href: "/kazi", label: tr("Kazi zangu", "My work") },
      { href: "/msaidizi", label: "AI Mentor" },
    ];
  }
  return [
    { href: "/studio", label: "Studio" },
    { href: "/studio/mapitio", label: tr("Mapitio", "Reviews") },
    { href: "/studio/zana", label: tr("Zana", "Tools") },
    ...(user.role === "super_admin"
      ? [
          { href: "/studio/watumiaji", label: tr("Watumiaji", "Users") },
          { href: "/studio/mapato", label: tr("Mapato", "Revenue") },
        ]
      : []),
    { href: "/kozi", label: tr("Katalogi", "Catalogue") },
  ];
}

function LanguageSwitch() {
  const { lang, setLang } = useLang();
  return (
    <div role="group" aria-label={tr("Lugha", "Language")} className="flex rounded-lg border border-input p-0.5 text-xs font-bold">
      {(["sw", "en"] as const).map((l) => (
        <button
          key={l}
          aria-pressed={lang === l}
          onClick={() => setLang(l)}
          title={l === "sw" ? "Kiswahili" : "English"}
          className={cn("rounded-md px-2.5 py-2", lang === l ? "bg-usiku text-white" : "text-muted-foreground hover:text-usiku")}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

export function SiteHeader() {
  const { user, ready, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const links = linksFor(user);
  const [menuOpen, setMenuOpen] = useState(false);
  const active = (href: string) =>
    href === "/studio" ? pathname === "/studio" || pathname.startsWith("/studio/kozi") : pathname.startsWith(href);

  async function signOut() {
    const ended = await logout();
    if (ended) toast.success(tr("Umetoka kwenye akaunti yako.", "You are logged out."));
    else {
      toast.warning(
        tr(
          "Umetoka kwenye kivinjari hiki, lakini hatukuweza kuifikia seva. Ukiwa kwenye kifaa cha watu wengi, ingia tena kisha utoke ukiwa na mtandao.",
          "You are logged out on this browser, but we could not reach the server. On a shared device, log in and out again once you are online.",
        ),
      );
    }
    router.push("/");
  }

  return (
    <header className="sticky top-0 z-40 border-b bg-white/90 backdrop-blur">
      <a
        href="#maudhui"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-usiku focus:px-4 focus:py-2 focus:text-white"
      >
        {tr("Ruka hadi maudhui", "Skip to content")}
      </a>
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 sm:px-6 lg:gap-6">
        <Logo compact={!!user} />
        <nav aria-label={tr("Menyu kuu", "Main menu")} className="hidden flex-1 items-center gap-1 lg:flex">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              aria-current={active(l.href) ? "page" : undefined}
              className={cn(
                "rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground hover:text-usiku",
                active(l.href) && "bg-anga text-usiku",
              )}
            >
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2 lg:ml-0">
          <LanguageSwitch />
          {!ready ? null : user ? (
            <>
              <NotificationBell />
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <button className="rounded-full" aria-label={tr("Akaunti yako", "Your account")}>
                    <Avatar className="size-9">
                      <AvatarFallback className="bg-usiku text-sm font-bold text-white">
                        {initials(user.name)}
                      </AvatarFallback>
                    </Avatar>
                  </button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-60">
                  <DropdownMenuLabel>
                    <span className="block truncate font-semibold text-foreground">{user.name}</span>
                    <span className="block truncate text-xs font-normal text-muted-foreground">
                      {ROLE[user.role]}, {user.email}
                    </span>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem asChild>
                    <Link href="/wasifu">
                      <UserRound /> {tr("Wasifu wangu", "My profile")}
                    </Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={signOut}>
                    <LogOut /> {tr("Toka", "Log out")}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </>
          ) : (
            <div className="hidden items-center gap-2 sm:flex">
              <Button variant="ghost" size="lg" asChild>
                <Link href="/ingia">{tr("Ingia", "Log in")}</Link>
              </Button>
              <Button size="lg" className="px-4" asChild>
                <Link href="/jisajili">{tr("Jisajili bure", "Sign up free")}</Link>
              </Button>
            </div>
          )}
          <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon-lg" className="lg:hidden" aria-label={tr("Fungua menyu", "Open menu")}>
                <Menu className="size-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-72 p-6">
              <SheetTitle className="font-heading text-usiku">{tr("Menyu", "Menu")}</SheetTitle>
              <SheetDescription className="sr-only">{tr("Viungo vya kurasa kuu", "Links to the main pages")}</SheetDescription>
              <nav aria-label={tr("Menyu ya simu", "Mobile menu")} className="mt-4 flex flex-col gap-1">
                {links.map((l) => (
                  <Link
                    key={l.href}
                    href={l.href}
                    onClick={() => setMenuOpen(false)}
                    aria-current={active(l.href) ? "page" : undefined}
                    className={cn("rounded-lg px-3 py-2.5 font-medium hover:bg-anga", active(l.href) && "bg-anga text-usiku")}
                  >
                    {l.label}
                  </Link>
                ))}
                {ready && !user && (
                  <>
                    <Link href="/ingia" className="rounded-lg px-3 py-2.5 font-medium hover:bg-anga" onClick={() => setMenuOpen(false)}>
                      {tr("Ingia", "Log in")}
                    </Link>
                    <Link href="/jisajili" className="rounded-lg bg-primary px-3 py-2.5 font-medium text-white" onClick={() => setMenuOpen(false)}>
                      {tr("Jisajili bure", "Sign up free")}
                    </Link>
                  </>
                )}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
