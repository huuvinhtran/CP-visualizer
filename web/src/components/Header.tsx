import type { ReactNode } from "react";
import { navigate } from "../lib/router";
import { useI18n } from "../i18n";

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
        <img src="/favicon.svg" alt="" width={22} height={22} />
        {t("app.name")}
        <span className="beta">{t("app.beta")}</span>
      </a>
      <div className="actions">{children}</div>
    </header>
  );
}

export function FooterLinks() {
  const { t, locale } = useI18n();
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
      {link("terms", t("nav.terms"))} · {link("privacy", t("nav.privacy"))} · <span>{t("footer.shortcuts")}</span>
    </footer>
  );
}
