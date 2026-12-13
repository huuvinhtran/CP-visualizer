// Dòng "Bước này" trong thanh điều khiển. Tên biến, giá trị, lời gọi in bằng font mono như trong code.
import { Fragment, useMemo } from "react";
import { useViewer } from "../../lib/store";
import { useI18n, type MessageKey, type TFn } from "../../i18n";
import { describeStep, type Item, type Where } from "./describeStep";

const ADD: Record<Where, MessageKey> = { end: "motion.add_end", front: "motion.add_front", top: "motion.add_top", in: "motion.add_in" };
const REMOVE: Record<Where, MessageKey> = { end: "motion.remove_end", front: "motion.remove_front", top: "motion.remove_top", in: "motion.remove_in" };
const PLAIN = new Set(["line", "count"]);

function message(it: Item): [MessageKey, Record<string, string | number>] {
  switch (it.kind) {
    case "start": return ["motion.start", { line: it.line }];
    case "call": return ["motion.call", { call: it.call }];
    case "return": return ["motion.return", { func: it.func, to: it.to }];
    case "swap": return ["motion.swap", { a: it.a, b: it.b }];
    case "set": return ["motion.set", { target: it.target, from: it.from, to: it.to }];
    case "init": return ["motion.init", { target: it.target, to: it.to }];
    case "decl": return ["motion.decl", { names: it.names }];
    case "add": return [ADD[it.where], { name: it.name, value: it.value }];
    case "remove": return [REMOVE[it.where], { name: it.name, value: it.value }];
    case "many": return ["motion.many", { name: it.name, count: it.count }];
    case "out": return ["motion.out", { text: it.text }];
    case "none": return ["motion.none", { line: it.line }];
    case "more": return ["motion.more", { count: it.count }];
  }
}

export function narrationText(t: TFn, items: Item[]): string {
  return items.map((it) => t(...message(it))).join("; ");
}

export function Rich({ template, vars }: { template: string; vars: Record<string, string | number> }) {
  return (
    <>
      {template.split(/\{(\w+)\}/).map((part, i) =>
        i % 2 === 0 ? <Fragment key={i}>{part}</Fragment> : PLAIN.has(part) ? <Fragment key={i}>{vars[part]}</Fragment> : <code key={i}>{vars[part]}</code>,
      )}
    </>
  );
}

export function StepNarration() {
  const { t } = useI18n();
  const trace = useViewer((s) => s.trace!);
  const step = useViewer((s) => s.step);
  const items = useMemo(() => describeStep(trace, step), [trace, step]);
  return (
    <div className="narration" title={narrationText(t, items)}>
      <span className="lbl">{t("motion.label")}</span>
      <span className="items">
        {items.map((it, i) => {
          const [k, vars] = message(it);
          return (
            <span key={i} className={"item" + (it.kind === "none" || it.kind === "more" ? " quiet" : "")}>
              <Rich template={t(k)} vars={vars} />
            </span>
          );
        })}
      </span>
    </div>
  );
}
