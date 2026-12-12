import { useEffect, useMemo } from "react";
import { I18nContext, makeT } from "./i18n";
import { navigate, parseRoute, useLocation } from "./lib/router";
import { EditorPage } from "./pages/EditorPage";
import { SharePage } from "./pages/SharePage";
import { LegalPage } from "./pages/LegalPage";

export function App() {
  const loc = useLocation();
  const route = parseRoute(loc.split("?")[0]);
  const locale = route.page === "redirect" ? "vi" : route.locale;
  const value = useMemo(() => ({ locale, t: makeT(locale) }), [locale]);

  useEffect(() => {
    if (route.page === "redirect") navigate(route.to, true);
  }, [route]);
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  return (
    <I18nContext.Provider value={value}>
      {route.page === "editor" && <EditorPage />}
      {route.page === "share" && <SharePage key={route.slug} slug={route.slug} />}
      {(route.page === "terms" || route.page === "privacy") && <LegalPage which={route.page} />}
    </I18nContext.Provider>
  );
}
