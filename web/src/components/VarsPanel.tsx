// Call stack (frame trong cùng ở trên, tô xanh) + biến toàn cục. Bấm hai nút mũi tên cạnh tên biến để nhảy
// tới lần đổi giá trị trước/sau của biến đó.
import { useMemo, useRef } from "react";
import type { Step, VarValue } from "../lib/types";
import { changeKey, findChange, isNum, prevValue, same, type VarPath } from "../lib/trace";
import { useViewer } from "../lib/store";
import { useI18n } from "../i18n";
import { ValueView, type Pointer } from "./ValueView";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { isElementCopy } from "../features/motion/planSeq";
import { useListMotion } from "../features/motion/hooks";

const POINTER_NAMES = ["i", "j", "k", "l", "r", "c", "lo", "hi", "mid", "left", "right", "pos", "idx", "p", "x", "y", "u", "v", "cur"];

function pointersOf(step: Step): Pointer[] {
  const fr = step.stack[step.stack.length - 1];
  if (!fr) return [];
  const out: Pointer[] = [];
  for (const n of POINTER_NAMES) {
    const val = fr.locals[n];
    if (val && val.kind === "scalar" && isNum(val.value) && Number.isInteger(val.value)) out.push({ name: n, index: val.value });
  }
  return out;
}

function VarsTable({ vars, pathOf }: { vars: Record<string, VarValue>; pathOf: (name: string) => VarPath }) {
  const { t } = useI18n();
  const steps = useViewer((s) => s.trace!.steps);
  const cur = useViewer((s) => s.step);
  const go = useViewer((s) => s.go);
  const idxNames = useViewer((s) => s.indexNames);
  const code = useViewer((s) => s.trace!.code);
  const from = useViewer((s) => s.from);
  const lines = useMemo(() => code.split("\n"), [code]);
  const keys = Object.keys(vars).filter((k) => !k.startsWith("__"));
  if (!keys.length) return <div className="muted small pad">{t("vars.none")}</div>;
  const pointers = pointersOf(steps[cur]);
  // chỉ khi vừa đi tới một bước: đi lùi thì giá trị cũ quay lại, không phải được chép
  const ran = cur > 0 && from === cur - 1 ? (lines[steps[cur - 1].line - 1] ?? "") : "";
  return (
    <table className="vars">
      <tbody>
        {keys.map((k) => {
          const v = vars[k];
          const path = pathOf(k);
          const prev = prevValue(steps, cur, path);
          // frame ngoài vừa lọt vào cửa sổ 40 frame của stack sâu không phải biến mới
          const isNew = cur > 0 && prev === undefined && path.scope === "l" && (!steps[cur].stack_truncated || path.frame === steps[cur].stack.length - 1);
          const chg = cur > 0 && prev !== undefined && !same(prev, v.value);
          const key = changeKey(path, steps, cur);
          const back = findChange(steps, cur, key, -1);
          const fwd = findChange(steps, cur, key, 1);
          return (
            <tr key={k} className={chg || isNew ? "chg" : ""}>
              <td className="k">
                <span title={v.type} tabIndex={-1}>
                  {k}
                </span>
                <span className="jump">
                  <button
                    className="mini"
                    disabled={back === null}
                    onClick={() => back !== null && go(back)}
                    title={t("vars.prev_change", { name: k })}
                    aria-label={t("vars.prev_change", { name: k })}
                  >
                    <ChevronLeft size={12} strokeWidth={2} aria-hidden />
                  </button>
                  <button
                    className="mini"
                    disabled={fwd === null}
                    onClick={() => fwd !== null && go(fwd)}
                    title={t("vars.next_change", { name: k })}
                    aria-label={t("vars.next_change", { name: k })}
                  >
                    <ChevronRight size={12} strokeWidth={2} aria-hidden />
                  </button>
                </span>
              </td>
              <td className="v">
                <ValueView v={v} prev={prev} pointers={pointers.filter((p) => idxNames.get(k)?.has(p.name))} copy={ran !== "" && isElementCopy(ran, k)} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function StackPanel() {
  const { t } = useI18n();
  const st = useViewer((s) => s.trace!.steps[s.step]);
  const frames = st.stack.map((fr, i) => ({ fr, i })).reverse(); // trong cùng ở trên
  const box = useRef<HTMLDivElement>(null);
  useListMotion(box);
  return (
    <div className="panel">
      <div className="ph">
        <h2>{t("panel.stack")}</h2>
        <span className="meta">{t("panel.depth", { depth: st.depth })}</span>
      </div>
      <div className="frames" ref={box}>
        {st.stack_truncated && <div className="muted small">{t("stack.truncated")}</div>}
        {groupElided(frames).map((g) =>
          "elided" in g ? (
            <div key={"e" + g.from} data-key={"e" + g.from} className="frame elided muted small">
              {t("stack.elided_group", { count: g.elided.length, funcs: summarizeFuncs(g.elided.map((x) => x.fr.func)) })}
            </div>
          ) : (
            <div key={g.i} data-key={g.i} className={"frame" + (g.i === st.stack.length - 1 ? " top" : "")}>
              <div className="fh">
                <span>{g.fr.func}()</span>
                <span className="meta">{t("stack.line", { line: g.fr.line })}</span>
              </div>
              <VarsTable vars={g.fr.locals} pathOf={(name) => ({ scope: "l", frame: g.i, name })} />
            </div>
          ),
        )}
      </div>
    </div>
  );
}

export function GlobalsPanel() {
  const { t } = useI18n();
  const globals = useViewer((s) => s.trace!.steps[s.step].globals);
  return (
    <div className="panel">
      <h2>{t("panel.globals")}</h2>
      <div className="pad">
        <VarsTable vars={globals} pathOf={(name) => ({ scope: "g", name })} />
      </div>
    </div>
  );
}

type FrameItem = { fr: { func: string; line: number; locals: Record<string, VarValue>; locals_elided?: boolean }; i: number };

/** Gộp các frame giữa stack sâu (không đọc biến) thành một dòng, thay vì hàng chục ô trống. */
function groupElided(frames: FrameItem[]): (FrameItem | { elided: FrameItem[]; from: number })[] {
  const out: (FrameItem | { elided: FrameItem[]; from: number })[] = [];
  for (const f of frames) {
    const last = out[out.length - 1];
    if (!f.fr.locals_elided) out.push(f);
    else if (last && "elided" in last) last.elided.push(f);
    else out.push({ elided: [f], from: f.i });
  }
  return out;
}

function summarizeFuncs(names: string[]): string {
  const counts = new Map<string, number>();
  for (const n of names) counts.set(n, (counts.get(n) ?? 0) + 1);
  return [...counts].map(([n, c]) => (c > 1 ? `${n}() ×${c}` : `${n}()`)).join(", ");
}
