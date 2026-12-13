// Trình xem trace: code + thanh tua + hình ngữ nghĩa + stack/biến + vào/ra.
// Màn hình hẹp (điện thoại): phát lại chỉ đọc với 3 tab Code / Hình / Vào-ra.
import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { useViewer } from "../lib/store";
import { setStepParam } from "../lib/router";
import { stdoutAt } from "../lib/trace";
import { useI18n } from "../i18n";
import { CodeView } from "./CodeView";
import { Controls } from "./Controls";
import { SemanticPanel } from "./Semantic";
import { GlobalsPanel, StackPanel } from "./VarsPanel";
import { useStepMotion } from "../features/motion/useStepMotion";
import { describeStep } from "../features/motion/describeStep";
import { narrationText, Rich } from "../features/motion/StepNarration";

function useNarrow() {
  const q = "(max-width: 820px)";
  const [narrow, setNarrow] = useState(() => window.matchMedia(q).matches);
  useEffect(() => {
    const m = window.matchMedia(q);
    const on = () => setNarrow(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return narrow;
}

function IOPanel() {
  const { t } = useI18n();
  const trace = useViewer((s) => s.trace!);
  const step = useViewer((s) => s.step);
  return (
    <div className="panel">
      <h2>{t("panel.io")}</h2>
      <div className="io">
        <div>
          <div className="lbl">{t("io.stdin")}</div>
          <pre>{trace.input || t("io.empty")}</pre>
        </div>
        <div>
          <div className="lbl">{t("io.stdout")}</div>
          <pre data-empty={t("io.empty")}>{stdoutAt(trace, step) || null}</pre>
        </div>
      </div>
    </div>
  );
}

function LiveRegion() {
  const { t } = useI18n();
  const step = useViewer((s) => s.step);
  const single = useViewer((s) => s.single);
  const playing = useViewer((s) => s.playing);
  const trace = useViewer((s) => s.trace!);
  const st = trace.steps[step];
  // chỉ đọc khi đi từng bước, không đọc khi tự chạy hay kéo thanh tua
  const msg = single && !playing ? `${t("aria.step", { step: step + 1, line: st.line, func: st.func })}. ${narrationText(t, describeStep(trace, step))}` : "";
  return (
    <div className="sr-only" aria-live="polite">
      {msg}
    </div>
  );
}

export function Viewer({ syncUrl = true }: { syncUrl?: boolean }) {
  const { t } = useI18n();
  const trace = useViewer((s) => s.trace);
  const step = useViewer((s) => s.step);
  const narrow = useNarrow();
  const predict = useViewer((s) => s.predict);
  const motion = useStepMotion();
  const [tab, setTab] = useState<"code" | "viz" | "io">("code");
  const hot = useMemo(() => {
    if (!trace || (trace.status !== "timeout" && trace.status !== "step_limit")) return undefined;
    const lc = Object.entries(trace.line_counts ?? {}).sort((a, b) => b[1] - a[1]).slice(0, 3);
    return new Set(lc.map(([l]) => +l));
  }, [trace]);

  // ?step=N (đếm từ 1) để gửi đúng bước cho người khác; cập nhật thưa
  useEffect(() => {
    if (!syncUrl || !trace) return;
    const id = window.setTimeout(() => setStepParam(step > 0 ? step + 1 : null), 300);
    return () => clearTimeout(id);
  }, [step, trace, syncUrl]);

  if (!trace) return null;
  if (!trace.steps.length) return <div className="muted pad">{t("viewer.no_steps")}</div>;

  const st = trace.steps[step];
  const head = (
    <div className="ph">
      <h2>{t("panel.code")}</h2>
      <span className="meta">
        <Rich template={t("viewer.lineinfo")} vars={{ func: `${st.func}()`, line: st.line }} />
      </span>
    </div>
  );
  const motionAttrs = { "data-motion": motion.on ? "on" : "off", style: { "--dur-step": `${motion.ms}ms` } as CSSProperties };
  const tabs = ["code", "viz", "io"] as const;

  if (narrow) {
    return (
      <div className="viewer narrow" {...motionAttrs}>
        <LiveRegion />
        <div className="tabs" role="tablist" style={{ "--tab": tabs.indexOf(tab) } as CSSProperties}>
          <span className="tab-ind" aria-hidden />
          {tabs.map((k) => (
            <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
              {t(`tab.${k}`)}
            </button>
          ))}
        </div>
        {tab === "code" && (
          <div className="panel">
            {head}
            <CodeView hotLines={hot} />
          </div>
        )}
        {tab === "viz" && (
          <>
            <SemanticPanel />
            <StackPanel />
            <GlobalsPanel />
          </>
        )}
        {tab === "io" && <IOPanel />}
        <Controls />
      </div>
    );
  }

  return (
    <div className="viewer" {...motionAttrs}>
      <LiveRegion />
      <Controls />
      <div className="viewer-grid">
        <div className="panel code-panel">
          {head}
          {predict && <div className="banner info">{t("viewer.predict_hint")}</div>}
          <CodeView hotLines={hot} />
        </div>
        <div className="side">
          <SemanticPanel />
          <StackPanel />
          <GlobalsPanel />
          <IOPanel />
        </div>
      </div>
    </div>
  );
}
