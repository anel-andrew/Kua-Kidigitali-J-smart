"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUp, BookOpen, Sparkles } from "@/components/icons";
import { ApiError, api } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { errorText, price } from "@/lib/sw";
import type { Chat } from "@/lib/types";
import { cn } from "@/lib/utils";

type Message =
  | { role: "user"; text: string }
  | { role: "tutor"; chat: Chat }
  | { role: "error"; text: string };

/** The AI tutor. The server limits answers to lessons this learner has unlocked; `versionId` narrows it to one course. */
export function TutorChat({ versionId, className }: { versionId?: string; className?: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  // Quick prompts from the product copy. They are sent in the language shown.
  const starters = versionId
    ? [
        tr("Nimekwama kwenye somo", "I'm stuck on a lesson"),
        tr("Nieleze somo hili kwa ufupi", "Summarise this lesson for me"),
        tr("Nipe mfano wa biashara ndogo", "Give me a small-business example"),
      ]
    : [
        tr("Nipendekezee kozi inayonifaa", "Recommend a course for me"),
        tr("Sina wateja, nisaidie", "I have no customers, help me"),
        tr("Nimekwama kwenye somo", "I'm stuck on a lesson"),
      ];

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages, busy]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    setDraft("");
    setMessages((m) => [...m, { role: "user", text: message }]);
    setBusy(true);
    try {
      const chat = await api<Chat>("/ai/chat", {
        method: "POST",
        body: { message, version_id: versionId ?? null },
      });
      setMessages((m) => [...m, { role: "tutor", chat }]);
    } catch (e) {
      const text =
        e instanceof ApiError && e.code === "PROVIDER_UNAVAILABLE"
          ? tr(
              "Kua AI Mentor hapatikani kwa sasa. Jaribu tena baada ya muda mfupi.",
              "Kua AI Mentor is unavailable right now. Try again in a little while.",
            )
          : errorText(e);
      setMessages((m) => [...m, { role: "error", text }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={cn("flex min-h-0 flex-1 flex-col", className)}>
      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4" aria-live="polite">
        {messages.length === 0 && (
          <div className="py-6">
            <div className="grid size-11 place-items-center rounded-2xl bg-anga text-primary">
              <Sparkles className="size-5" />
            </div>
            <p className="mt-4 font-heading text-xl font-bold text-usiku">
              {tr("Habari, mimi ni Kua AI Mentor", "Hello, I'm Kua AI Mentor")}
            </p>
            <p className="mt-1 text-sm text-muted-foreground">
              {tr(
                "Niulize kuhusu masomo yako au kozi inayokufaa. Majibu yangu yanatoka kwenye masomo uliyoyafungua, na kila jibu linaonyesha somo lilikotoka.",
                "Ask me about your lessons or which course suits you. My answers come from the lessons you have unlocked, and each one shows the lesson it came from. I answer in Swahili.",
              )}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {starters.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="rounded-full border border-input px-3.5 py-1.5 text-sm hover:border-primary hover:text-primary"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <p key={i} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-usiku px-4 py-2.5 break-words text-white">
              {m.text}
            </p>
          ) : m.role === "error" ? (
            <p key={i} role="alert" className="max-w-[85%] rounded-2xl border border-destructive/30 bg-destructive/5 px-4 py-2.5 text-sm">
              {m.text}
            </p>
          ) : (
            <div key={i} className="max-w-[92%]">
              <p className="rounded-2xl rounded-bl-md bg-anga px-4 py-3 leading-relaxed break-words whitespace-pre-wrap">
                {m.chat.answer}
              </p>
              {m.chat.sources.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {m.chat.sources.map((s, j) => (
                    <li key={j}>
                      <Link
                        href={`/jifunze/${s.version_id}?sehemu=${s.unit_id}`}
                        className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:border-primary hover:text-primary"
                      >
                        <BookOpen className="size-3" /> {s.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
              {m.chat.recommendations.length > 0 && (
                <div className="mt-3 rounded-xl border p-3">
                  <p className="text-xs font-semibold text-muted-foreground">
                    {tr("Kozi zinazoweza kukusaidia", "Courses that could help")}
                  </p>
                  <ul className="mt-1.5 space-y-1">
                    {m.chat.recommendations.map((r) => (
                      <li key={r.version_id}>
                        <Link href={`/kozi/${r.version_id}`} className="flex justify-between gap-3 text-sm hover:text-primary">
                          <span className="font-medium">{r.title}</span>
                          <span className="shrink-0 text-muted-foreground">
                            {price({ access_type: r.price_tzs ? "paid" : "free", price_tzs: r.price_tzs })}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ),
        )}
        {busy && (
          <p role="status" className="flex w-fit items-center gap-1.5 rounded-2xl bg-anga px-4 py-3">
            <span className="sr-only">{tr("Kua AI Mentor anaandika", "Kua AI Mentor is typing")}</span>
            {[0, 1, 2].map((d) => (
              <span
                key={d}
                className="size-2 animate-bounce rounded-full bg-primary"
                style={{ animationDelay: `${d * 120}ms` }}
              />
            ))}
          </p>
        )}
        <div ref={end} />
      </div>
      <form
        className="flex items-end gap-2 border-t bg-white p-3"
        onSubmit={(e) => {
          e.preventDefault();
          send(draft);
        }}
      >
        <label htmlFor="tutor-input" className="sr-only">
          {tr("Swali lako", "Your question")}
        </label>
        <textarea
          id="tutor-input"
          rows={1}
          value={draft}
          maxLength={2000}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(draft);
            }
          }}
          placeholder={tr("Andika swali lako hapa", "Type your question here")}
          className="max-h-32 min-h-11 flex-1 resize-none rounded-xl border border-input px-3.5 py-2.5 outline-none focus:border-primary"
        />
        <button
          type="submit"
          disabled={!draft.trim() || busy}
          aria-label={tr("Tuma swali", "Send question")}
          className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary text-white disabled:opacity-40"
        >
          <ArrowUp className="size-5" />
        </button>
      </form>
    </div>
  );
}
