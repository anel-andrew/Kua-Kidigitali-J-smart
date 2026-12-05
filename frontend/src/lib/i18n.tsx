"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

export type Lang = "sw" | "en";

const STORAGE_KEY = "kk_lang";

// The active language lives at module level so plain functions (error text, formatters) can read
// it without a hook. LangProvider owns it and remounts the page tree when it changes, which
// re-evaluates every tr() call.
let current: Lang = "sw";

export const getLang = (): Lang => current;

/** Interface text in both languages, kept side by side: tr("Kozi", "Courses"). Swahili is the default. */
export function tr(sw: string, en: string): string {
  return current === "en" ? en : sw;
}

/** A lookup table with one set of labels per language; reads follow the active language. */
export function localized<K extends string>(tables: Record<Lang, Record<K, string>>): Record<K, string> {
  return new Proxy({} as Record<K, string>, {
    get: (_, key: string) => tables[current][key as K],
  });
}

const LangContext = createContext<{ lang: Lang; setLang: (lang: Lang) => void }>({
  lang: "sw",
  setLang: () => {},
});

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setState] = useState<Lang>("sw");

  // Pages are prerendered in Swahili; a saved English preference is applied after hydration.
  useEffect(() => {
    let saved: string | null = null;
    try {
      saved = window.localStorage.getItem(STORAGE_KEY);
    } catch {
      /* storage blocked: stay with the default */
    }
    if (saved === "en") {
      current = "en";
      document.documentElement.lang = "en";
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reading browser storage on mount
      setState("en");
    }
  }, []);

  const setLang = useCallback((next: Lang) => {
    current = next;
    document.documentElement.lang = next;
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* the choice still applies for this visit */
    }
    setState(next);
  }, []);

  return (
    <LangContext.Provider value={{ lang, setLang }}>
      {/* The key remounts the tree on a switch so every tr() call is evaluated again. */}
      <div key={lang} className="contents">
        {children}
      </div>
    </LangContext.Provider>
  );
}

export const useLang = () => useContext(LangContext);
