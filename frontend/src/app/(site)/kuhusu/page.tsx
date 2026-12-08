"use client";

import Link from "next/link";
import { tr } from "@/lib/i18n";
import { usePageTitle } from "@/components/states";
import { Awards, HowItWorks, Team } from "@/components/about-blocks";
import { Photo } from "@/components/photo";
import { Button } from "@/components/ui/button";

export default function AboutPage() {
  usePageTitle(tr("Kuhusu", "About"));
  return (
    <>
      <section className="bg-anga">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-14 sm:px-6 lg:grid-cols-[1.2fr_1fr] lg:py-20">
          <div className="min-w-0">
            <h1 className="text-4xl leading-tight font-extrabold text-usiku sm:text-5xl">
              {tr("Kuhusu Kua Kidijitali", "About Kua Kidijitali")}
            </h1>
            <p className="mt-5 max-w-2xl text-lg leading-relaxed text-foreground/85">
              {tr(
                "Kua Kidijitali ni jukwaa la kisasa la mafunzo ya kidijitali na AI kwa vitendo, kwa lugha ya Kiswahili. Limebuniwa mahususi kuwawezesha wajasiriamali, vijana na wataalamu nchini Tanzania kumudu ujuzi wa kidijitali na Akili Mnemba (AI) ili kukuza biashara na vipato vyao.",
                "Kua Kidijitali is a modern platform for practical digital and AI training, taught in Swahili. It is built to help entrepreneurs, young people and professionals in Tanzania master digital skills and artificial intelligence (AI) so they can grow their businesses and incomes.",
              )}
            </p>
          </div>
          <div className="aspect-[5/3] overflow-hidden rounded-3xl shadow-[0_30px_60px_-25px_rgba(24,37,120,0.55)]">
            <Photo
              src="/images/about.jpg"
              alt={tr(
                "Wajasiriamali wawili wenye furaha wakitumia simu zao na taa ya kurekodia kwenye duka lao la nguo",
                "Two smiling entrepreneurs using their phones with a ring light in their clothing shop",
              )}
            />
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="max-w-3xl space-y-5 text-[1.0625rem] leading-relaxed">
          <p>
            {tr(
              "Tunaamini kuwa teknolojia haipaswi kuwa ngumu au ya nadharia pekee. Ndiyo maana badala ya masomo marefu yanayochosha, tunakupa video fupi za hatua kwa hatua, mifano halisi iliyo tayari kutumika (templates), na zana za AI zilizotafsiriwa kwa mazingira ya biashara za Kitanzania.",
              "We believe technology should not be hard or purely theoretical. So instead of long, tiring lessons, we give you short step-by-step videos, real ready-to-use examples (templates), and AI tools adapted to how business works in Tanzania.",
            )}
          </p>
          <p>
            {tr(
              "Kupitia Kua Kidijitali unasoma kwa muda wako, popote ulipo, kwa kutumia simu yako janja au kompyuta, na unaanza kuona matokeo kwenye biashara yako siku hiyohiyo.",
              "With Kua Kidijitali you study in your own time, wherever you are, on your smartphone or computer, and you start seeing results in your business the same day.",
            )}
          </p>
          <p>
            {tr(
              "Kua Kidijitali ni ubunifu na zao la mafunzo kutoka Jsmart Digitech, kampuni inayojikita katika kukuza biashara kidijitali nchini Tanzania, pamoja na Visionary Youth Organization, taasisi ya vijana inayowezesha vijana katika maendeleo binafsi, uchumi na teknolojia.",
              "Kua Kidijitali is a training product created by Jsmart Digitech, a company focused on growing businesses digitally in Tanzania, together with Visionary Youth Organization, a youth institution that supports young people in personal development, the economy and technology.",
            )}
          </p>
        </div>
      </section>

      <section className="bg-usiku text-white">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[1fr_1.2fr]">
          <div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/images/jsmart-digitech.jpg" alt="JSmart DigiTech" width={96} height={96} className="size-24 rounded-2xl" />
            <h2 className="mt-6 text-3xl font-extrabold">{tr("JSmart DigiTech kwenye UTV, Azam TV", "JSmart DigiTech on UTV, Azam TV")}</h2>
            <p className="mt-3 leading-relaxed text-white/80">
              {tr(
                "Tazama makala ya teknolojia ambamo mwanzilishi wetu, Johanitha Jeremiah, anaeleza kazi ya JSmart DigiTech.",
                "Watch the technology feature in which our founder, Johanitha Jeremiah, talks about the work of JSmart DigiTech.",
              )}
            </p>
            <a
              href="https://www.youtube.com/@jsmartdigitech"
              target="_blank"
              rel="noreferrer"
              className="mt-5 inline-block font-semibold underline underline-offset-4 hover:text-anga"
            >
              {tr("Tazama video zaidi kwenye YouTube", "See more videos on YouTube")}
            </a>
          </div>
          <iframe
            src="https://www.youtube-nocookie.com/embed/rZ0CoayfZkg"
            title={tr("Makala ya teknolojia ya UTV na Johanitha Jeremiah", "UTV technology feature with Johanitha Jeremiah")}
            loading="lazy"
            allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen"
            className="aspect-video w-full rounded-2xl border border-white/20"
          />
        </div>
      </section>

      <section className="border-b bg-white">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="pb-10 text-3xl font-extrabold text-usiku">
            {tr("Jinsi jukwaa linavyofanya kazi", "How the platform works")}
          </h2>
          <HowItWorks />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <h2 className="pb-8 text-3xl font-extrabold text-usiku">{tr("Tuzo na utambuzi", "Recognition and awards")}</h2>
        <Awards />
      </section>

      <section id="timu" className="scroll-mt-20 bg-anga">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="pb-8 text-3xl font-extrabold text-usiku">{tr("Timu ya Kua Kidijitali", "The Kua Kidijitali team")}</h2>
          <Team />
          <Button className="mt-12 h-12 rounded-xl px-6 text-base" asChild>
            <Link href="/kozi">{tr("Anza kujifunza sasa", "Start learning now")}</Link>
          </Button>
        </div>
      </section>
    </>
  );
}
