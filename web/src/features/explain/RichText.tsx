// Hiển thị lời giải thích bằng text node; [L12], [L3-L5] thành nút tô dòng, [S42] (đếm từ 1) thành nút tới
// bước, `code` thành <code>. Không bao giờ dùng HTML từ model.
import { Fragment, type ReactNode } from "react";
import { useViewer } from "../../lib/store";
import { useI18n } from "../../i18n";

const TOKEN = /\[L(\d+)(?:\s*[-–]\s*L?(\d+))?\]|\[S(\d+)\]|`([^`\n]+)`/g;

export function RichText({ text }: { text: string }) {
  const { t } = useI18n();
  const setEvidence = useViewer((s) => s.setEvidence);
  const go = useViewer((s) => s.go);
  const hasTrace = useViewer((s) => (s.trace?.steps.length ?? 0) > 0);
  const out: ReactNode[] = [];
  let last = 0;
  let k = 0;
  for (const m of text.matchAll(TOKEN)) {
    if (m.index! > last) out.push(<Fragment key={k++}>{text.slice(last, m.index)}</Fragment>);
    if (m[1]) {
      const a = +m[1];
      const b = m[2] ? +m[2] : a;
      const lines = Array.from({ length: Math.min(b - a + 1, 200) }, (_, i) => a + i);
      const label = a === b ? t("ai.line", { n: a }) : t("ai.lines", { a, b });
      out.push(
        <button key={k++} className="cite" onMouseEnter={() => setEvidence(lines)} onMouseLeave={() => setEvidence([])} onFocus={() => setEvidence(lines)} onBlur={() => setEvidence([])}>
          {label}
        </button>,
      );
    } else if (m[3]) {
      const s = +m[3];
      out.push(
        <button key={k++} className="cite" disabled={!hasTrace} onClick={() => go(s - 1, true)} title={t("ai.go_step")}>
          {t("ai.step", { n: s })}
        </button>,
      );
    } else {
      out.push(<code key={k++}>{m[4]}</code>);
    }
    last = m.index! + m[0].length;
  }
  if (last < text.length) out.push(<Fragment key={k++}>{text.slice(last)}</Fragment>);
  return <p>{out}</p>;
}
