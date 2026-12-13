// Thanh tua + phím tắt. Phím (kiểu VisuAlgo / VS Code): ←/→ bước, Space chạy/dừng, −/+ tốc độ,
// Home/End, PageUp/PageDown ±10 bước, F10 bước qua, F11 bước vào, Shift+F11 ra khỏi hàm.
// Không dùng phím chữ (đụng bộ gõ Telex/VNI) và tắt hết khi đang gõ trong editor/ô nhập.
import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { SPEEDS, useViewer } from "../lib/store";
import { callMarks } from "../lib/trace";
import { useI18n } from "../i18n";
import { ArrowUpFromDot, Pause, Play, RedoDot, SkipBack, SkipForward, StepBack, StepForward } from "lucide-react";
import { StepNarration } from "../features/motion/StepNarration";

const JUMP = 10;

const TOGGLE_INPUTS = new Set(["checkbox", "radio", "button", "submit", "reset"]);

/** Phím đang dành cho ô nhập/editor (không xử lý phím tắt). Ô đánh dấu (vd. "Đoán dòng
 *  tiếp theo") vẫn cho phím mũi tên đi bước, chỉ giữ Space để bật/tắt chính nó. */
function isTyping(e: KeyboardEvent): boolean {
  const el = e.target as HTMLElement | null;
  if (!el) return false;
  if (el.isContentEditable || el.closest(".monaco-editor")) return true;
  if (el.tagName === "INPUT" && TOGGLE_INPUTS.has((el as HTMLInputElement).type)) return e.key === " " || e.key === "Enter";
  return ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);
}

export function stepActions() {
  const s = useViewer.getState;
  const n = () => s().trace?.steps.length ?? 0;
  return {
    next: () => {
      const st = s();
      if (st.predict && st.step < n() - 1) return false; // dự đoán: phải bấm dòng
      st.go(st.step + 1, true);
      return true;
    },
    prev: () => s().go(s().step - 1, true),
    first: () => s().go(0),
    last: () => s().go(n() - 1),
    jump: (d: number) => s().go(s().step + d),
    over: () => {
      // F10: bước tới bước kế tiếp có độ sâu ≤ độ sâu hiện tại
      const { trace, step, go } = s();
      if (!trace) return;
      const d = trace.steps[step].depth;
      for (let i = step + 1; i < trace.steps.length; i++) if (trace.steps[i].depth <= d) return go(i, true);
      go(trace.steps.length - 1);
    },
    out: () => {
      const { trace, step, go } = s();
      if (!trace) return;
      const d = trace.steps[step].depth;
      for (let i = step + 1; i < trace.steps.length; i++) if (trace.steps[i].depth < d) return go(i, true);
      go(trace.steps.length - 1);
    },
  };
}

export function Controls() {
  const { t } = useI18n();
  const trace = useViewer((s) => s.trace!);
  const step = useViewer((s) => s.step);
  const playing = useViewer((s) => s.playing);
  const speed = useViewer((s) => s.speed);
  const predict = useViewer((s) => s.predict);
  const guesses = useViewer((s) => s.guesses);
  const correct = useViewer((s) => s.correct);
  const { go, setPlaying, setSpeed, setPredict } = useViewer.getState();
  const a = useMemo(stepActions, []);
  const total = trace.steps.length;
  const marks = useMemo(() => callMarks(trace.steps), [trace.steps]);
  const [draft, setDraft] = useState<string | null>(null);

  // tự chạy
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      const st = useViewer.getState();
      if (st.step >= total - 1) st.setPlaying(false);
      else st.go(st.step + 1);
    }, SPEEDS[speed]);
    return () => clearInterval(id);
  }, [playing, speed, total]);

  // useLayoutEffect: gắn phím tắt trước khi trình duyệt vẽ thanh điều khiển, nếu không phím
  // bấm ngay khi trình xem vừa hiện (người dùng nhanh tay, test e2e) bị mất.
  useLayoutEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e) || e.ctrlKey || e.metaKey || e.altKey) return;
      const st = useViewer.getState();
      let handled = true;
      switch (e.key) {
        case "ArrowRight": a.next(); break;
        case "ArrowLeft": a.prev(); break;
        case "Home": a.first(); break;
        case "End": a.last(); break;
        case "PageDown": a.jump(JUMP); break;
        case "PageUp": a.jump(-JUMP); break;
        case " ":
          if (!st.predict) {
            if (!st.playing && st.step >= (st.trace?.steps.length ?? 0) - 1) st.go(0);
            st.setPlaying(!st.playing);
          }
          break;
        case "-": case "_": st.setSpeed(st.speed - 1); break;
        case "+": case "=": st.setSpeed(st.speed + 1); break;
        case "F10": a.over(); break;
        case "F11": if (e.shiftKey) a.out(); else a.next(); break;
        default: handled = false;
      }
      if (handled) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [a]);

  const togglePlay = () => {
    const st = useViewer.getState();
    if (!st.playing && st.step >= total - 1) go(0); // ở bước cuối: chạy lại từ đầu
    setPlaying(!st.playing);
  };

  const commitDraft = () => {
    if (draft !== null && /^\d+$/.test(draft)) go(parseInt(draft, 10) - 1);
    setDraft(null);
  };

  return (
    <div className="controls" role="toolbar" aria-label={t("ctl.toolbar")}>
      <div className="row">
        <span className="group">
          <button className="icon" onClick={a.first} title={t("ctl.first")} aria-label={t("ctl.first")}>
            <SkipBack size={16} strokeWidth={1.75} aria-hidden />
          </button>
          <button className="jump-n" onClick={() => a.jump(-JUMP)} title={t("ctl.back_n", { n: JUMP })} aria-label={t("ctl.back_n", { n: JUMP })}>
            −{JUMP}
          </button>
          <button className="icon" onClick={a.prev} title={t("ctl.prev")} aria-label={t("ctl.prev")}>
            <StepBack size={16} strokeWidth={1.75} aria-hidden />
          </button>
          <button className="play" onClick={togglePlay} disabled={predict} title={t("ctl.play_title")}>
            {playing ? <Pause size={16} strokeWidth={1.75} aria-hidden /> : <Play size={16} strokeWidth={1.75} aria-hidden />}
            {playing ? t("ctl.pause") : t("ctl.play")}
          </button>
          <button className="icon" onClick={a.next} title={t("ctl.next")} aria-label={t("ctl.next")}>
            <StepForward size={16} strokeWidth={1.75} aria-hidden />
          </button>
          <button className="jump-n" onClick={() => a.jump(JUMP)} title={t("ctl.fwd_n", { n: JUMP })} aria-label={t("ctl.fwd_n", { n: JUMP })}>
            +{JUMP}
          </button>
          <button className="icon" onClick={a.last} title={t("ctl.last")} aria-label={t("ctl.last")}>
            <SkipForward size={16} strokeWidth={1.75} aria-hidden />
          </button>
        </span>
        <span className="group">
          <button className="act" onClick={a.over} title={t("ctl.over")}>
            <RedoDot size={16} strokeWidth={1.75} aria-hidden />
            <span className="lbl">{t("ctl.over_label")}</span>
          </button>
          <button className="act" onClick={a.out} title={t("ctl.out")}>
            <ArrowUpFromDot size={16} strokeWidth={1.75} aria-hidden />
            <span className="lbl">{t("ctl.out_label")}</span>
          </button>
        </span>
        <span className="stepbox">
          {t("ctl.step")}
          <input
            aria-label={t("ctl.step_input")}
            inputMode="numeric"
            value={draft ?? String(step + 1)}
            onChange={(e) => setDraft(e.target.value.replace(/\D/g, "").slice(0, 7))}
            onBlur={commitDraft}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitDraft();
              if (e.key === "Escape") setDraft(null);
            }}
            size={Math.max(3, String(total).length)}
          />
          <span>/ {total}</span>
        </span>
        <label className="speed">
          {t("ctl.speed")}
          <input type="range" min={0} max={SPEEDS.length - 1} value={speed} onChange={(e) => setSpeed(+e.target.value)} />
        </label>
        <label className="toggle">
          <input type="checkbox" checked={predict} onChange={(e) => setPredict(e.target.checked)} /> {t("ctl.predict")}
        </label>
        {guesses > 0 && <span className="score">{t("ctl.score", { correct, guesses })}</span>}
      </div>
      <div className="slider-wrap">
        <input
          type="range"
          className="slider"
          min={0}
          max={Math.max(0, total - 1)}
          value={step}
          onChange={(e) => go(+e.target.value)}
          aria-label={t("ctl.slider")}
        />
        <div className="marks" aria-hidden>
          {total > 1 &&
            marks.map((m) => <span key={m.step} className="mark" style={{ left: `${(m.step / (total - 1)) * 100}%` }} title={t("ctl.call_mark", { func: m.func, step: m.step + 1 })} />)}
        </div>
      </div>
      <StepNarration />
    </div>
  );
}
