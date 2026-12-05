"use client";

import Link from "next/link";
import { FolderDown, Languages, Smartphone, Timer, Sparkles } from "@/components/icons";
import { homeFor, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import type { Paged, VersionSummary } from "@/lib/types";
import { Awards, HowItWorks } from "@/components/about-blocks";
import { CourseCard, CourseGridSkeleton } from "@/components/course-card";
import { HeroPhoto } from "@/components/hero-photo";
import { Empty, ErrorState, usePageTitle } from "@/components/states";
import { Button } from "@/components/ui/button";

export default function HomePage() {
  usePageTitle(null);
  const { user } = useAuth();
  const courses = useApi<Paged<VersionSummary>>("/courses", { page_size: 6 });

  // Headline, sub-headline, buttons and the four strengths come from the product team's copy document.
  const strengths = [
    {
      icon: Timer,
      title: tr("Mafunzo ya kujitegemea", "100% self-paced"),
      text: tr(
        "Hakuna kusubiri ratiba za darasa. Ukilipia unaingia darasani mara moja na kusoma kwa muda na kasi yako, popote ulipo.",
        "No waiting for class timetables. Once you pay you are in the classroom straight away, studying in your own time and at your own pace, wherever you are.",
      ),
    },
    {
      icon: Languages,
      title: tr("Lugha rahisi ya Kiswahili", "Plain, simple Swahili"),
      text: tr(
        "Mafunzo ya vitendo bila nadharia ngumu za TEHAMA, rahisi kueleweka hata kwa mtu asiye na msingi wa TEHAMA.",
        "Practical training without heavy ICT theory, easy to follow even with no ICT background.",
      ),
    },
    {
      icon: FolderDown,
      title: tr("Kifurushi cha vifaa", "A ready-made toolkit"),
      text: tr(
        "Templates za Canva, majedwali ya biashara, na maktaba ya AI prompts.",
        "Canva templates, business spreadsheets and a library of AI prompts.",
      ),
    },
    {
      icon: Smartphone,
      title: tr("Malipo rahisi", "Easy payment"),
      text: tr(
        "Lipia kwa M-Pesa, Mixx by Yas au Airtel Money, moja kwa moja kutoka kwenye simu yako.",
        "Pay with M-Pesa, Mixx by Yas or Airtel Money, straight from your phone.",
      ),
    },
  ];

  return (
    <>
      <section className="bg-anga">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-14 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div className="min-w-0">
            <h1 className="text-4xl leading-[1.05] font-extrabold text-usiku sm:text-5xl">
              {tr(
                "Jukwaa la kidijitali linalompa mjasiriamali ujuzi wa kidijitali na AI wa kukuza biashara.",
                "The digital platform that gives entrepreneurs the digital and AI skills to grow a business.",
              )}
            </h1>
            <p className="mt-5 max-w-xl text-lg text-foreground/80">
              {tr(
                "Jifunze kwa vitendo kupitia video fupi za hatua kwa hatua, violezo (templates) vilivyo tayari kutumika, na msaidizi wa AI kwa lugha rahisi ya Kiswahili, ili uanze kuona matokeo kwenye biashara na kipato chako siku hiyohiyo.",
                "Learn by doing with short step-by-step videos, ready-to-use templates and an AI assistant in plain Swahili, so you start seeing results in your business and income the same day.",
              )}
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button className="h-12 rounded-xl bg-usiku px-6 text-base hover:bg-usiku/90" asChild>
                <Link href="/kozi">{tr("Anza kujifunza sasa", "Start learning now")}</Link>
              </Button>
              <Button
                variant="outline"
                className="h-12 rounded-xl border-2 border-primary bg-white px-6 text-base text-primary hover:bg-white hover:text-usiku"
                asChild
              >
                <Link href="/msaidizi">
                  <Sparkles /> {tr("Uliza Kua AI Mentor", "Ask Kua AI Mentor")}
                </Link>
              </Button>
            </div>
            {user && (
              <p className="mt-4 text-sm">
                <Link href={homeFor(user)} className="font-semibold text-primary hover:underline">
                  {tr(
                    `Karibu tena, ${user.name.split(" ")[0]}. Endelea ulipoishia.`,
                    `Welcome back, ${user.name.split(" ")[0]}. Pick up where you left off.`,
                  )}
                </Link>
              </p>
            )}
          </div>
          <HeroPhoto />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <h2 className="max-w-2xl text-3xl font-extrabold text-usiku">
          {tr("Kwa nini wajasiriamali wanachagua Kua Kidijitali", "Why entrepreneurs choose Kua Kidijitali")}
        </h2>
        <ul className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2">
          {strengths.map((s) => (
            <li key={s.title} className="flex gap-4">
              <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-usiku text-white">
                <s.icon className="size-6" strokeWidth={1.75} />
              </span>
              <div>
                <h3 className="text-xl font-bold text-usiku">{s.title}</h3>
                <p className="mt-1 leading-relaxed text-muted-foreground">{s.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="border-y bg-white">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <div className="flex items-end justify-between gap-4 pb-8">
            <h2 className="text-3xl font-extrabold text-usiku">{tr("Kozi zetu", "Our courses")}</h2>
            <Link href="/kozi" className="text-sm font-semibold text-primary hover:underline">
              {tr("Tazama kozi zote", "See all courses")}
            </Link>
          </div>
          {courses.isPending ? (
            <CourseGridSkeleton />
          ) : courses.isError ? (
            <ErrorState error={courses.error} retry={() => courses.refetch()} />
          ) : courses.data.items.length === 0 ? (
            <Empty
              title={tr("Kozi za kwanza zinaandaliwa", "The first courses are on their way")}
              hint={tr(
                "Fungua akaunti sasa ili upate arifa kozi zikichapishwa.",
                "Create an account now to be notified when courses are published.",
              )}
            >
              <Button size="lg" asChild>
                <Link href="/jisajili">{tr("Fungua akaunti", "Create an account")}</Link>
              </Button>
            </Empty>
          ) : (
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {courses.data.items.map((v) => (
                <CourseCard key={v.id} version={v} />
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <h2 className="pb-10 text-3xl font-extrabold text-usiku">
          {tr("Hatua tatu rahisi", "Three simple steps")}
        </h2>
        <HowItWorks />
      </section>

      <section className="bg-anga">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="pb-8 text-3xl font-extrabold text-usiku">{tr("Tuzo na utambuzi wetu", "Our recognition and awards")}</h2>
          <Awards />
        </div>
      </section>

      {!user && (
        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-6 rounded-3xl bg-usiku px-8 py-10 text-white">
            <div>
              <h2 className="text-3xl font-extrabold">{tr("Anza na somo la kwanza leo", "Start your first lesson today")}</h2>
              <p className="mt-2 text-white/80">
                {tr(
                  "Kufungua akaunti ni bure na kunachukua dakika moja.",
                  "Creating an account is free and takes a minute.",
                )}
              </p>
            </div>
            <Button className="h-12 rounded-xl bg-white px-6 text-base text-usiku hover:bg-anga" asChild>
              <Link href="/jisajili">{tr("Fungua akaunti bure", "Create a free account")}</Link>
            </Button>
          </div>
        </section>
      )}
    </>
  );
}
