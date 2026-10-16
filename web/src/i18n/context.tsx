import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from "react";
import type { Locale, Translations } from "./types";
import { en } from "./en";

// Keep English in the initial shell as a safe, synchronous fallback. Every other
// locale is a separate Vite chunk and is fetched only when selected. This avoids
// shipping all 17 translation dictionaries on the first dashboard load.
const LOCALE_LOADERS: Record<Locale, () => Promise<Translations>> = {
  en: async () => en,
  zh: () => import("./zh").then(({ zh }) => zh),
  "zh-hant": () => import("./zh-hant").then(({ zhHant }) => zhHant),
  ja: () => import("./ja").then(({ ja }) => ja),
  de: () => import("./de").then(({ de }) => de),
  es: () => import("./es").then(({ es }) => es),
  fr: () => import("./fr").then(({ fr }) => fr),
  tr: () => import("./tr").then(({ tr }) => tr),
  uk: () => import("./uk").then(({ uk }) => uk),
  af: () => import("./af").then(({ af }) => af),
  ko: () => import("./ko").then(({ ko }) => ko),
  it: () => import("./it").then(({ it }) => it),
  ga: () => import("./ga").then(({ ga }) => ga),
  pt: () => import("./pt").then(({ pt }) => pt),
  ru: () => import("./ru").then(({ ru }) => ru),
  hu: () => import("./hu").then(({ hu }) => hu),
  ar: () => import("./ar").then(({ ar }) => ar),
};

// Locales whose script flows right-to-left. Consumed by the provider to set the
// document direction so Tailwind's logical utilities (ms-/me-, ps-/pe-) flip.
const RTL_LOCALES = new Set<Locale>(["ar"]);

// Display metadata for the language picker — endonym (native name) so users
// recognize their language even if they don't speak the current UI language.
export const LOCALE_META: Record<Locale, { name: string }> = {
  en: { name: "English" },
  zh: { name: "简体中文" },
  "zh-hant": { name: "繁體中文" },
  ja: { name: "日本語" },
  de: { name: "Deutsch" },
  es: { name: "Español" },
  fr: { name: "Français" },
  tr: { name: "Türkçe" },
  uk: { name: "Українська" },
  af: { name: "Afrikaans" },
  ko: { name: "한국어" },
  it: { name: "Italiano" },
  ga: { name: "Gaeilge" },
  pt: { name: "Português" },
  ru: { name: "Русский" },
  hu: { name: "Magyar" },
  ar: { name: "العربية" },
};

const SUPPORTED_LOCALES = Object.keys(LOCALE_LOADERS) as Locale[];
const STORAGE_KEY = "ethos-locale-v2";

function isLocale(value: string): value is Locale {
  return (SUPPORTED_LOCALES as string[]).includes(value);
}

function getInitialLocale(): Locale {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored && isLocale(stored)) return stored;
  } catch {
    // SSR or privacy mode
  }
  return "en";
}

interface I18nContextValue {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: Translations;
}

const I18nContext = createContext<I18nContextValue>({
  locale: "en",
  setLocale: () => {},
  t: en,
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(getInitialLocale);
  const [translations, setTranslations] = useState<Translations>(en);

  const setLocale = useCallback((l: Locale) => {
    setLocaleState(l);
    try {
      localStorage.setItem(STORAGE_KEY, l);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.lang = locale;
    document.documentElement.dir = RTL_LOCALES.has(locale) ? "rtl" : "ltr";

    let cancelled = false;
    void LOCALE_LOADERS[locale]().then((loaded) => {
      if (!cancelled) setTranslations(loaded);
    }).catch(() => {
      // Keep the English shell usable if a locale chunk is unavailable offline.
      if (!cancelled) setTranslations(en);
    });
    return () => { cancelled = true; };
  }, [locale]);

  const value: I18nContextValue = {
    locale,
    setLocale,
    t: translations,
  };

  return (
    <I18nContext.Provider value={value}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  return useContext(I18nContext);
}
