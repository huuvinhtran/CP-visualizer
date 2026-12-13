import type { ReactNode } from "react";
import { navigate } from "../lib/router";
import { useI18n, type MessageKey } from "../i18n";

const SHORTCUTS: [string[], MessageKey][] = [
  [["←", "→"], "key.step"],
  [["Space"], "key.play"],
  [["−", "+"], "key.speed"],
  [["Home", "End"], "key.ends"],
  [["PgUp", "PgDn"], "key.jump"],
  [["F10"], "key.over"],
  [["⇧F11"], "key.out"],
  [["Ctrl", "Enter"], "key.run"],
];

export function Header({ children }: { children?: ReactNode }) {
  const { t, locale } = useI18n();
  return (
    <header className="top">
      <a
        className="brand"
        href={`/${locale}/`}
        onClick={(e) => {
          e.preventDefault();
          navigate(`/${locale}/`);
        }}
      >
        <img src="/favicon.svg" alt="" width={24} height={24} />
        {t("app.name")}
        <span className="beta">{t("app.beta")}</span>
      </a>
      <div className="actions">{children}</div>
    </header>
  );
}

export function FooterLinks() {
  const { t, locale } = useI18n();
  const other = locale === "vi" ? "en" : "vi";
  const switchLang = () => navigate(location.pathname.replace(/^\/(vi|en)(?=\/|$)/, `/${other}`) + location.search);
  const link = (path: string, label: string) => (
    <a
      href={`/${locale}/${path}`}
      onClick={(e) => {
        e.preventDefault();
        navigate(`/${locale}/${path}`);
      }}
    >
      {label}
    </a>
  );
  return (
    <footer className="links">
      {link("terms", t("nav.terms"))}
      {link("privacy", t("nav.privacy"))}
      <a
        href={`/${other}/`}
        lang={other}
        onClick={(e) => {
          e.preventDefault();
          switchLang();
        }}
      >
        {t("nav.other_lang")}
      </a>
      <span className="keys">
        <span className="sr-only">{t("footer.shortcuts")}</span>
        {SHORTCUTS.map(([keys, label]) => (
          <span className="key" key={label}>
            {keys.map((k) => (
              <kbd key={k}>{k}</kbd>
            ))}
            <span>{t(label)}</span>
          </span>
        ))}
      </span>
    </footer>
  );
}
