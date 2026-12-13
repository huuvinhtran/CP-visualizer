// Code chỉ đọc với hai mũi tên kiểu Python Tutor: xanh nhạt = dòng vừa chạy, đỏ = dòng sắp chạy
// (mũi tên đỏ nằm trên vạch dòng hiện tại, trượt theo bước: features/motion/ExecBar.tsx).
// Bấm một dòng: chạy tới lần thực thi kế tiếp của dòng đó (hoặc đoán dòng trong chế độ dự đoán).
import { useEffect, useMemo, useRef } from "react";
import { useViewer } from "../lib/store";
import { findLine, lineHits } from "../lib/trace";
import { useI18n } from "../i18n";
import { ArrowRight } from "lucide-react";
import { ExecBar } from "../features/motion/ExecBar";

export function CodeView({ hotLines }: { hotLines?: Set<number> }) {
  const { t } = useI18n();
  const trace = useViewer((s) => s.trace!);
  const cur = useViewer((s) => s.step);
  const predict = useViewer((s) => s.predict);
  const evidence = useViewer((s) => s.evidenceLines);
  const go = useViewer((s) => s.go);
  const guess = useViewer((s) => s.guess);
  const lines = useMemo(() => trace.code.split("\n"), [trace.code]);
  const hits = useMemo(() => lineHits(trace.steps), [trace.steps]);
  const boxRef = useRef<HTMLDivElement>(null);
  const flashRef = useRef<{ line: number; ok: boolean } | null>(null);

  const steps = trace.steps;
  const nextLine = steps[cur]?.line;
  const prevLine = cur > 0 ? steps[cur - 1].line : null;
  const errLine = cur === steps.length - 1 ? (trace.stopped_line ?? (steps[cur]?.error ? nextLine : null)) : null;

  useEffect(() => {
    if (predict) return;
    // chỉ cuộn trong khung code, không cuộn cả trang (scrollIntoView kéo cả trang theo)
    const box = boxRef.current;
    const el = box?.querySelector<HTMLElement>(`[data-line="${nextLine}"]`);
    if (!box || !el) return;
    const top = el.offsetTop, bottom = top + el.offsetHeight, pad = 3 * el.offsetHeight;
    if (top < box.scrollTop + pad) box.scrollTop = Math.max(0, top - pad);
    else if (bottom > box.scrollTop + box.clientHeight - pad) box.scrollTop = bottom - box.clientHeight + pad;
  }, [nextLine, predict]);

  const onLine = (n: number) => {
    if (predict) {
      if (cur >= steps.length - 1) return;
      const ok = steps[cur + 1].line === n;
      guess(ok);
      flashRef.current = { line: n, ok };
      const el = boxRef.current?.querySelector<HTMLElement>(`[data-line="${n}"]`);
      el?.classList.add(ok ? "guess-ok" : "guess-bad");
      setTimeout(() => el?.classList.remove("guess-ok", "guess-bad"), 700);
      go(cur + 1, true);
      return;
    }
    const to = findLine(steps, cur, n, 1);
    if (to !== null) go(to, true);
  };

  return (
    <div className="code" ref={boxRef} role="list" aria-label={t("code.aria")}>
      <ExecBar line={nextLine} err={errLine === nextLine} />
      {lines.map((l, i) => {
        const n = i + 1;
        const cls = [
          "ln",
          n === nextLine ? "cur" : "",
          n === prevLine && n !== nextLine ? "prev" : "",
          evidence.includes(n) ? "ev" : "",
          hotLines?.has(n) ? "hot" : "",
          n === errLine ? "err" : "",
          hits.has(n) ? "" : "never",
        ].join(" ");
        return (
          <div key={i} className={cls} data-line={n} role="listitem" onClick={() => onLine(n)} title={hits.has(n) ? t("code.line_title", { n, hits: hits.get(n)! }) : t("code.never_ran")}>
            <span className="arrow" aria-hidden>
              {n === prevLine && n !== nextLine ? (
                <span className="a-prev">
                  <ArrowRight size={14} strokeWidth={2.25} />
                </span>
              ) : null}
            </span>
            <span className="no">{n}</span>
            <span className="src">{l || " "}</span>
          </div>
        );
      })}
    </div>
  );
}
