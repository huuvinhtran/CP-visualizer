// Hình theo ngữ nghĩa: segment tree (kiểu VisuAlgo: nút rộng theo đoạn, nhãn [l, r]), DSU (rừng),
// Fenwick (ô i phụ trách đoạn [i − lowbit(i) + 1, i]). Vẽ bằng SVG, chữ qua text node.
import { useRef } from "react";
import type { Json, Step } from "../lib/types";
import { fmt, innermostInt, isNum, same } from "../lib/trace";
import { useViewer } from "../lib/store";
import { useI18n } from "../i18n";
import { useRiseOnChange } from "../features/motion/hooks";
import { edgeKey, useTreeMotion } from "../features/motion/useTreeMotion";

interface Node {
  id: number;
  label: string;
  sub?: string;
  x: number;
  y: number;
  w?: number;
}

function TreeSVG({ nodes, edges, hl, path, chg }: { nodes: Node[]; edges: [number, number][]; hl: Set<number>; path?: Set<number>; chg: Set<number> }) {
  const svg = useRef<SVGSVGElement>(null);
  useTreeMotion(svg, nodes, edges);
  if (!nodes.length) return null;
  const W = Math.max(...nodes.map((n) => n.x + (n.w ?? 38) / 2)) + 12;
  const H = Math.max(...nodes.map((n) => n.y)) + 34;
  const pos = new Map(nodes.map((n) => [n.id, n]));
  // vị trí nằm ở transform của nút (không ở x, y của từng hình) để useTreeMotion trượt cả nút
  return (
    <svg ref={svg} width={W} height={H} className="tree" role="img">
      {edges.map(([a, b]) => {
        const A = pos.get(a), B = pos.get(b);
        if (!A || !B) return null;
        const on = path?.has(a) && path?.has(b);
        return <line key={edgeKey(a, b)} data-e={edgeKey(a, b)} x1={A.x} y1={A.y} x2={B.x} y2={B.y} className={on ? "edge on" : "edge"} />;
      })}
      {nodes.map((n) => {
        const w = n.w ?? 38;
        const cls = ["node", hl.has(n.id) ? "hl" : path?.has(n.id) ? "path" : "", chg.has(n.id) ? "chg" : ""].join(" ");
        return (
          <g key={n.id} data-id={n.id} className={cls} transform={`translate(${n.x} ${n.y})`}>
            <rect x={-w / 2} y={-11} width={w} height={22} rx={6} />
            <text x={0} y={4} textAnchor="middle">
              {n.label}
            </text>
            {n.sub && (
              <text x={0} y={22} textAnchor="middle" className="sub">
                {n.sub}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

const asArr = (v: Json | undefined): Json[] => (Array.isArray(v) ? v : []);

/** Các giá trị `id` của mọi frame trên stack (đường đi từ gốc tới nút đang xét). */
function stackIds(step: Step, names: string[]): Set<number> {
  const s = new Set<number>();
  for (const fr of step.stack)
    for (const n of names) {
      const v = fr.locals[n]?.value;
      if (isNum(v)) {
        s.add(v);
        break;
      }
    }
  return s;
}

const ID_NAMES = ["id", "node", "nd", "k", "p", "v", "idx", "x", "i"];

function SegmentTree({ name, base }: { name: string; base?: 0 | 1 }) {
  const { t } = useI18n();
  const step = useViewer((s) => s.trace!.steps[s.step]);
  const prevStep = useViewer((s) => (s.step > 0 ? s.trace!.steps[s.step - 1] : null));
  const arr = asArr(step.globals[name]?.value);
  const prev = asArr(prevStep?.globals[name]?.value);
  const nVar = step.globals["n"]?.value;
  const n = isNum(nVar) && nVar > 0 && nVar <= 64 ? nVar : null;
  const nodes: Node[] = [];
  const edges: [number, number][] = [];

  if (n !== null && base !== undefined) {
    // bố cục theo đoạn [l, r]: nút đặt giữa các ô lá nó phụ trách (giống VisuAlgo)
    const CW = 46;
    const lo = base, hi = base + n - 1;
    // mảng toàn cục trong trace bị cắt đuôi toàn 0: nút ngoài phần đã ghi có giá trị 0
    const walk = (id: number, l: number, r: number, d: number) => {
      const x = 14 + ((l - lo + r - lo + 1) / 2) * CW;
      nodes.push({ id, label: fmt(arr[id] ?? 0), sub: `[${l},${r}]`, x, y: 18 + d * 48, w: Math.min(CW * (r - l + 1) - 6, 60) });
      if (l === r) return;
      const m = Math.floor((l + r) / 2);
      edges.push([id, 2 * id], [id, 2 * id + 1]);
      walk(2 * id, l, m, d + 1);
      walk(2 * id + 1, m + 1, r, d + 1);
    };
    walk(1, lo, hi, 0);
  } else {
    const maxDepth = Math.floor(Math.log2(Math.max(1, arr.length - 1))) + 1;
    const W = Math.max(320, Math.pow(2, maxDepth - 1) * 44);
    for (let i = 1; i < arr.length; i++) {
      const d = Math.floor(Math.log2(i)), cnt = Math.pow(2, d), k = i - cnt;
      nodes.push({ id: i, label: fmt(arr[i]), sub: `#${i}`, x: 20 + (k + 0.5) * (W / cnt), y: 18 + d * 46 });
      if (i > 1) edges.push([Math.floor(i / 2), i]);
    }
  }
  const id = innermostInt(step, ID_NAMES);
  const path = stackIds(step, ID_NAMES);
  const chg = new Set(prevStep ? nodes.filter((nd) => !same(prev[nd.id], arr[nd.id])).map((nd) => nd.id) : []);
  return (
    <div className="sem">
      <div className="cap">{t("sem.segtree", { name, id: id ?? "—" })}</div>
      {nodes.length ? <TreeSVG nodes={nodes} edges={edges} hl={new Set(id !== null ? [id] : [])} path={path} chg={chg} /> : <div className="muted">{t("sem.empty")}</div>}
    </div>
  );
}

function DSU({ name }: { name: string }) {
  const { t } = useI18n();
  const step = useViewer((s) => s.trace!.steps[s.step]);
  const prevStep = useViewer((s) => (s.step > 0 ? s.trace!.steps[s.step - 1] : null));
  const p = asArr(step.globals[name]?.value);
  const prev = asArr(prevStep?.globals[name]?.value);
  const kids = new Map<number, number[]>();
  const roots: number[] = [];
  p.forEach((par, i) => {
    if (!isNum(par)) return;
    if (par === i || par < 0) roots.push(i);
    else kids.set(par, [...(kids.get(par) ?? []), i]);
  });
  const nodes: Node[] = [];
  const edges: [number, number][] = [];
  let xc = 20;
  const seen = new Set<number>();
  const place = (u: number, d: number): number => {
    seen.add(u);
    const xs: number[] = [];
    for (const c of kids.get(u) ?? []) {
      if (seen.has(c) || d > 40) continue;
      xs.push(place(c, d + 1));
      edges.push([u, c]);
    }
    const x = xs.length ? (xs[0] + xs[xs.length - 1]) / 2 : (xc += 46) - 23;
    nodes.push({ id: u, label: String(u), x, y: 18 + d * 46 });
    return x;
  };
  // gốc 0 không ai nối vào thường là ô thừa của mảng 1-based
  roots.filter((r) => r !== 0 || kids.has(0)).forEach((r) => place(r, 0));
  const chg = new Set(prevStep ? p.map((x, i) => (!same(prev[i], x) ? i : -1)).filter((i) => i >= 0) : []);
  const x = innermostInt(step, ["x", "u", "a", "v", "b"]);
  return (
    <div className="sem">
      <div className="cap">{t("sem.dsu", { name })}</div>
      {nodes.length ? <TreeSVG nodes={nodes} edges={edges} hl={new Set(x !== null ? [x] : [])} chg={chg} /> : <div className="muted">{t("sem.empty")}</div>}
    </div>
  );
}

function Fenwick({ name }: { name: string }) {
  const { t } = useI18n();
  const step = useViewer((s) => s.trace!.steps[s.step]);
  const prevStep = useViewer((s) => (s.step > 0 ? s.trace!.steps[s.step - 1] : null));
  const raw = asArr(step.globals[name]?.value);
  // mảng toàn cục bị cắt đuôi toàn 0: đệm 0 tới n (nếu biết n) để thấy đủ các ô
  const nVar = step.globals["n"]?.value;
  const want = isNum(nVar) && nVar > 0 && nVar < 64 ? nVar + 1 : raw.length;
  const b = raw.length >= want ? raw : [...raw, ...Array<Json>(want - raw.length).fill(0)];
  // bước trước cũng bị cắt đuôi 0: ô ngoài độ dài cũ là 0, không phải "vừa đổi"
  const prev = asArr(prevStep?.globals[name]?.value);
  const i = innermostInt(step, ["i", "x", "idx", "p", "pos"]);
  const box = useRef<HTMLSpanElement>(null);
  useRiseOnChange(box);
  return (
    <div className="sem">
      <div className="cap">{t("sem.fenwick", { name })}</div>
      <span className="arr" ref={box}>
        {b.slice(1).map((x, k) => {
          const idx = k + 1;
          const lo = idx - (idx & -idx) + 1;
          return (
            <span key={idx} className={"cell" + (prevStep && !same(idx < prev.length ? prev[idx] : 0, x) ? " chg" : "") + (i === idx ? " hl" : "")} data-cell={idx}>
              <i>{idx}</i>
              <span className="cv">{fmt(x)}</span>
              <i>
                [{lo}..{idx}]
              </i>
            </span>
          );
        })}
      </span>
    </div>
  );
}

export function SemanticPanel() {
  const { t } = useI18n();
  const hints = useViewer((s) => s.hints);
  const globals = useViewer((s) => s.trace!.steps[s.step].globals);
  const parts = [];
  if (hints.segment_tree && globals[hints.segment_tree]) parts.push(<SegmentTree key="seg" name={hints.segment_tree} base={hints.segment_base} />);
  if (hints.dsu && globals[hints.dsu]) parts.push(<DSU key="dsu" name={hints.dsu} />);
  if (hints.fenwick && globals[hints.fenwick]) parts.push(<Fenwick key="bit" name={hints.fenwick} />);
  if (!parts.length) return null;
  return (
    <div className="panel">
      <h2>{t("panel.semantic")}</h2>
      {parts}
    </div>
  );
}
