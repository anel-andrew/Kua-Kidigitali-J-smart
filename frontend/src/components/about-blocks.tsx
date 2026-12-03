"use client";

import { Award } from "@/components/icons";
import { tr } from "@/lib/i18n";
import { initials } from "@/lib/sw";

// Copy on this page comes from the product team's "Kurasa za Mfumo" document.

export function HowItWorks() {
  const steps = [
    {
      title: tr("Chagua kozi au uliza AI", "Choose a course or ask the AI"),
      text: tr(
        "Chagua kozi unayohitaji, au muulize Kua AI Mentor akuchagulie somo sahihi.",
        "Pick the course you need, or ask Kua AI Mentor to point you to the right lesson.",
      ),
    },
    {
      title: tr("Lipia kwa simu yako", "Pay with your phone"),
      text: tr(
        "Kamilisha malipo haraka kupitia M-Pesa, Mixx by Yas au Airtel Money.",
        "Complete payment quickly with M-Pesa, Mixx by Yas or Airtel Money.",
      ),
    },
    {
      title: tr("Jifunze kwa kasi yako", "Learn at your own pace"),
      text: tr(
        "Ingia darasani mara moja, tazama video fupi za hatua kwa hatua, na pakua violezo vya kutumia kwenye biashara yako.",
        "Enter the classroom straight away, follow short step-by-step videos, and download templates to use in your business.",
      ),
    },
  ];
  return (
    <ol className="grid gap-x-8 gap-y-10 md:grid-cols-3">
      {steps.map((s, i) => (
        <li key={i} className="relative border-t-2 border-usiku pt-5">
          <span className="absolute -top-4 left-0 grid size-8 place-items-center rounded-full bg-usiku font-heading text-sm font-bold text-white">
            {i + 1}
          </span>
          <h3 className="text-lg font-bold text-usiku">{s.title}</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{s.text}</p>
        </li>
      ))}
    </ol>
  );
}

export function Awards() {
  const awards = [
    {
      name: "TEHAMA Award 2026",
      by: tr("Imeandaliwa na ICT Commission Tanzania", "Organised by the ICT Commission Tanzania"),
      detail: tr(
        "Kipengele cha Women in ICT, kundi la Digital Business Innovation. Mshindi: Madam Johanitha Jeremiah.",
        "Women in ICT category, Digital Business Innovation sub-category. Winner: Madam Johanitha Jeremiah.",
      ),
    },
    {
      name: "Women Power for Development Awards 2025",
      by: tr(
        "Imeandaliwa na taasisi ya Women Power for Development",
        "Organised by Women Power for Development",
      ),
      detail: tr("Kipengele cha Mwanamke kwenye sekta ya Teknolojia.", "Woman in the Technology Sector category."),
    },
  ];
  return (
    <ul className="grid gap-5 md:grid-cols-2">
      {awards.map((a) => (
        <li key={a.name} className="flex gap-4 rounded-2xl border-2 border-usiku bg-white p-6">
          <Award className="size-9 shrink-0 text-primary" strokeWidth={1.5} />
          <div>
            <h3 className="text-xl font-extrabold text-usiku">{a.name}</h3>
            <p className="mt-1 text-sm font-medium">{a.by}</p>
            <p className="mt-2 text-sm text-muted-foreground">{a.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

// To add a photo: put a square image in public/images/team/ and set `photo` to its path. Use only
// photos the person or the company has supplied; a name search can return a different person.
const TEAM: { name: string; role?: [string, string]; photo?: string }[] = [
  {
    name: "Johanitha Jeremiah",
    role: ["Mwanzilishi na Mkurugenzi Mtendaji, JSmart DigiTech", "Founder and CEO, JSmart DigiTech"],
    // From the company's own UTV feature thumbnail on its YouTube channel, where she is named.
    photo: "/images/team/johanitha-jeremiah.jpg",
  },
  { name: "Anel Tem" },
  { name: "Brian Kachocho" },
  { name: "Charles Mwita" },
  { name: "Casto Malimali" },
];

export function Team() {
  return (
    <ul className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
      {TEAM.map((member) => (
        <li key={member.name}>
          {member.photo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={member.photo} alt={member.name} width={96} height={96} className="size-24 rounded-2xl object-cover" />
          ) : (
            <span className="grid size-24 place-items-center rounded-2xl bg-usiku font-heading text-2xl font-extrabold text-white">
              {initials(member.name)}
            </span>
          )}
          <p className="mt-3 font-heading font-bold text-usiku">{member.name}</p>
          {member.role && <p className="mt-0.5 text-sm text-muted-foreground">{tr(member.role[0], member.role[1])}</p>}
        </li>
      ))}
    </ul>
  );
}
