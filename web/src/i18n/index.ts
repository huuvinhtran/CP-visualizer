// F13: mọi chuỗi giao diện nằm trong messages/<ngôn ngữ>.json. Thêm ngôn ngữ = thêm một file
// cùng bộ khoá (test i18n.test.ts kiểm tra). URL quyết định ngôn ngữ: /vi/..., /en/...
import { createContext, useContext } from "react";
import vi from "./messages/vi.json";
import en from "./messages/en.json";

export type Messages = typeof vi;
export type MessageKey = keyof Messages;
export const LOCALES = { vi, en } as const satisfies Record<string, Messages>;
export type Locale = keyof typeof LOCALES;
export const DEFAULT_LOCALE: Locale = "vi";

export function isLocale(x: string | undefined): x is Locale {
  return !!x && Object.prototype.hasOwnProperty.call(LOCALES, x);
}

export type TFn = (key: MessageKey, vars?: Record<string, string | number>) => string;

export function makeT(locale: Locale): TFn {
  const m = LOCALES[locale] as Messages;
  return (key, vars) => {
    let s: string = m[key] ?? (vi as Messages)[key] ?? key;
    if (vars) s = s.replace(/\{(\w+)\}/g, (all, k: string) => (k in vars ? String(vars[k]) : all));
    return s;
  };
}

/** Dịch mã lỗi của API (`error.code`) sang câu theo ngôn ngữ; không có thì dùng câu dự phòng. */
export function errorText(t: TFn, code: string, fallback?: string): string {
  const key = `err.${code}` as MessageKey;
  const s = t(key);
  return s === key ? fallback || t("err.unknown") : s;
}

export const I18nContext = createContext<{ locale: Locale; t: TFn }>({ locale: DEFAULT_LOCALE, t: makeT(DEFAULT_LOCALE) });
export const useI18n = () => useContext(I18nContext);
