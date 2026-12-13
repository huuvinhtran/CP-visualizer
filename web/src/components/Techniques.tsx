// Nhãn kỹ thuật (luật tĩnh của engine) + độ phức tạp ước lượng. Rê chuột: tô dòng làm bằng chứng.
import { Fragment, useState } from "react";
import type { Detection, Technique } from "../lib/types";
import { useViewer } from "../lib/store";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { techGroup, techName } from "../i18n/techniques";
import { Check, Flag } from "lucide-react";

// "O((n + q) · α(n)) + O((n + q) log n)" → từng hạng tử O(...) để mỗi hạng tử không bị ngắt dòng giữa ngoặc
function terms(estimate: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < estimate.length; i++) {
    const c = estimate[i];
    if (c === "(") depth++;
    else if (c === ")") depth--;
    else if (depth === 0 && estimate.startsWith(" + ", i)) {
      out.push(estimate.slice(start, i));
      start = i + 3;
      i += 2;
    }
  }
  out.push(estimate.slice(start));
  return out;
}

export function Techniques({ detection, status, feedbackTarget }: { detection: Detection | null; status?: string | null; feedbackTarget?: { run_id?: string; share_slug?: string } }) {
  const { t, locale } = useI18n();
  const setEvidence = useViewer((s) => s.setEvidence);
  const [reported, setReported] = useState<Set<string>>(new Set());
  if (!detection) {
    if (status === "timeout") return <div className="chips muted small">{t("tech.timeout")}</div>;
    return null;
  }
  const report = async (tech: Technique) => {
    if (!feedbackTarget || reported.has(tech.id)) return;
    try {
      await api.feedback({ kind: "label_wrong", technique_id: tech.id, ...feedbackTarget });
      setReported(new Set([...reported, tech.id]));
    } catch {
      /* phản hồi là phụ: bỏ qua lỗi */
    }
  };
  return (
    <div className="techs">
      <div className="chips">
        {detection.techniques.map((tech) => (
          <span
            key={tech.id}
            className={"chip" + (tech.primary === false ? " secondary" : "")}
            onMouseEnter={() => setEvidence(tech.evidence.map((e) => e.line))}
            onMouseLeave={() => setEvidence([])}
            title={t("tech.title", { group: techGroup(locale, tech.group), ref: tech.reference ?? "", lines: tech.evidence.map((e) => e.line).join(", ") })}
          >
            <span className={"lv " + tech.level}>{tech.level}</span>
            {techName(locale, tech)}
            {feedbackTarget && (
              <button className="mini flag" onClick={() => report(tech)} disabled={reported.has(tech.id)} title={t("tech.report")} aria-label={t("tech.report")}>
                {reported.has(tech.id) ? <Check size={14} strokeWidth={1.75} aria-hidden /> : <Flag size={14} strokeWidth={1.75} aria-hidden />}
              </button>
            )}
          </span>
        ))}
        {!detection.techniques.length && <span className="muted small">{t("tech.none")}</span>}
      </div>
      {detection.complexity?.estimate && (
        <div className="complexity">
          <span>
            {t("tech.complexity")}
            <b>
              {terms(detection.complexity.estimate).map((x, i) => (
                <Fragment key={i}>
                  {i > 0 && " + "}
                  <span className="term">{x}</span>
                </Fragment>
              ))}
            </b>
          </span>
          {detection.max_level && <span>{t("tech.max_level", { level: detection.max_level })}</span>}
        </div>
      )}
    </div>
  );
}
