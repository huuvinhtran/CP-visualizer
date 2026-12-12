// Router tối giản (History API): /<ngôn ngữ>/, /<ngôn ngữ>/s/<slug>, /<ngôn ngữ>/terms, /<ngôn ngữ>/privacy.
import { useSyncExternalStore } from "react";
import { DEFAULT_LOCALE, isLocale, type Locale } from "../i18n";

export type Route =
  | { page: "editor"; locale: Locale }
  | { page: "share"; locale: Locale; slug: string }
  | { page: "terms"; locale: Locale }
  | { page: "privacy"; locale: Locale }
  | { page: "redirect"; to: string };

export function parseRoute(pathname: string): Route {
  const parts = pathname.split("/").filter(Boolean);
  if (!isLocale(parts[0])) return { page: "redirect", to: `/${DEFAULT_LOCALE}/` };
  const locale = parts[0];
  if (parts.length === 1) return { page: "editor", locale };
  if (parts[1] === "s" && parts.length === 3 && /^[A-Za-z0-9_-]{4,32}$/.test(parts[2]))
    return { page: "share", locale, slug: parts[2] };
  if (parts[1] === "terms" && parts.length === 2) return { page: "terms", locale };
  if (parts[1] === "privacy" && parts.length === 2) return { page: "privacy", locale };
  return { page: "redirect", to: `/${locale}/` };
}

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());
window.addEventListener("popstate", notify);

export function navigate(to: string, replace = false) {
  if (replace) history.replaceState(null, "", to);
  else history.pushState(null, "", to);
  notify();
}

export function useLocation(): string {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => location.pathname + location.search,
  );
}

/** Đổi ?step=N mà không thêm mục lịch sử (gọi thưa, sau khi dừng tua). */
export function setStepParam(step1: number | null) {
  const u = new URL(location.href);
  if (step1 === null) u.searchParams.delete("step");
  else u.searchParams.set("step", String(step1));
  history.replaceState(null, "", u.pathname + u.search + u.hash);
}
