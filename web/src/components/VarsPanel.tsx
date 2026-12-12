// Call stack (frame trong cùng ở trên, tô xanh) + biến toàn cục. Bấm ‹ › cạnh tên biến để nhảy
// tới lần đổi giá trị trước/sau của biến đó.
import type { Step, VarValue } from "../lib/types";
import { changeKey, findChange, isNum, prevValue, same, type VarPath } from "../lib/trace";
import { useViewer } from "../lib/store";
import { useI18n } from "../i18n";
import { ValueView, type Pointer } from "./ValueView";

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
  const keys = Object.keys(vars).filter((k) => !k.startsWith("__"));
  if (!keys.length) return <div className="muted small pad">{t("vars.none")}</div>;
  const pointers = pointersOf(steps[cur]);
  return (
    <table className="vars">
      <tbody>
        {keys.map((k) => {
          const v = vars[k];
          const path = pathOf(k);
          const prev = prevValue(steps, cur, path);
          const isNew = cur > 0 && prev === undefined && path.scope === "l";
          const chg = cur > 0 && prev !== undefined && !same(prev, v.value);
          const key = changeKey(path, steps, cur);
          const back = findChange(steps, cur, key, -1);
          const fwd = findChange(steps, cur, key, 1);
          return (
            <tr key={k} className={chg || isNew ? "chg" : ""}>
              <td className="k">
                <span title={v.type}>{k}</span>
                <span className="jump">
                  <button
                    className="mini"
                    disabled={back === null}
                    onClick={() => back !== null && go(back)}
                    title={t("vars.prev_change", { name: k })}
                    aria-label={t("vars.prev_change", { name: k })}
                  >
                    ‹
                  </button>
                  <button
                    className="mini"
                    disabled={fwd === null}
                    onClick={() => fwd !== null && go(fwd)}
                    title={t("vars.next_change", { name: k })}
                    aria-label={t("vars.next_change", { name: k })}
                  >
                    ›
                  </button>
                </span>
              </td>
              <td className="v">
                <ValueView v={v} prev={prev} pointers={pointers.filter((p) => idxNames.get(k)?.has(p.name))} />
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
  return (
    <div className="panel">
      <h2>
        {t("panel.stack")} <span>{t("panel.depth", { depth: st.depth })}</span>
      </h2>
      <div className="frames">
        {st.stack_truncated && <div className="muted small">{t("stack.truncated")}</div>}
        {frames.map(({ fr, i }) => (
          <div key={i} className={"frame" + (i === st.stack.length - 1 ? " top" : "")}>
            <div className="fh">
              {fr.func}()<span>{t("stack.line", { line: fr.line })}</span>
            </div>
            {fr.locals_elided ? (
              <div className="muted small pad">{t("stack.elided")}</div>
            ) : (
              <VarsTable vars={fr.locals} pathOf={(name) => ({ scope: "l", frame: i, name })} />
            )}
          </div>
        ))}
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
