import { useI18n, type MessageKey } from "../i18n";
import { FooterLinks, Header } from "../components/Header";

// Văn bản nằm trong file ngôn ngữ: legal.<trang>.title và legal.<trang>.p1..pN
export function LegalPage({ which }: { which: "terms" | "privacy" }) {
  const { t } = useI18n();
  const paras: string[] = [];
  for (let i = 1; i <= 12; i++) {
    const k = `legal.${which}.p${i}` as MessageKey;
    const s = t(k);
    if (s === k) break;
    paras.push(s);
  }
  return (
    <div className="page">
      <Header />
      <main className="single legal">
        <h1>{t(`legal.${which}.title` as MessageKey)}</h1>
        {paras.map((p, i) => (
          <p key={i}>{p}</p>
        ))}
        <FooterLinks />
      </main>
    </div>
  );
}
