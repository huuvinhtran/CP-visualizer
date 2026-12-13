// Cây SVG (DSU, segment tree): nút trượt tới chỗ mới, cạnh đi theo hai đầu, nút và cạnh mới hiện dần.
// Vẽ bằng requestAnimationFrame vì cạnh phải bám đúng hai nút đang chạy; mỗi khung chỉ đổi transform
// của nút và toạ độ của đoạn thẳng trong SVG, không đụng tới bố cục trang.
import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";
import { bezier, easeOut, type Pt } from "./flip";
import { useStepMotion } from "./useStepMotion";

export interface TreePos {
  id: number;
  x: number;
  y: number;
}

export const edgeKey = (a: number, b: number) => `${a}-${b}`;

export function useTreeMotion(svg: RefObject<SVGSVGElement | null>, nodes: TreePos[], edges: [number, number][]) {
  const motion = useStepMotion();
  const last = useRef<{ pos: Map<number, Pt>; edges: Set<string> } | null>(null);
  const raf = useRef(0);
  useLayoutEffect(() => {
    cancelAnimationFrame(raf.current);
    const pos = new Map(nodes.map((n) => [n.id, { x: n.x, y: n.y }]));
    const edgeSet = new Set(edges.map(([a, b]) => edgeKey(a, b)));
    const prev = last.current;
    last.current = { pos, edges: edgeSet };
    const root = svg.current;
    if (!root) return;
    const gs = [...root.querySelectorAll<SVGGElement>("g[data-id]")];
    const ls = [...root.querySelectorAll<SVGLineElement>("line[data-e]")];
    const draw = (at: (id: number) => Pt, k: number) => {
      for (const g of gs) {
        const id = Number(g.dataset.id);
        const p = at(id);
        g.setAttribute("transform", `translate(${p.x} ${p.y})`);
        g.style.opacity = prev && k < 1 && !prev.pos.has(id) ? String(k) : "";
      }
      for (const l of ls) {
        const [a, b] = l.dataset.e!.split("-").map(Number);
        const A = at(a);
        const B = at(b);
        l.setAttribute("x1", String(A.x));
        l.setAttribute("y1", String(A.y));
        l.setAttribute("x2", String(B.x));
        l.setAttribute("y2", String(B.y));
        l.style.opacity = prev && k < 1 && !prev.edges.has(l.dataset.e!) ? String(k) : "";
      }
    };
    const final = (id: number) => pos.get(id) ?? { x: 0, y: 0 };
    const moved =
      !!prev &&
      (nodes.some((n) => {
        const p = prev.pos.get(n.id);
        return !p || p.x !== n.x || p.y !== n.y;
      }) ||
        edges.some(([a, b]) => !prev.edges.has(edgeKey(a, b))));
    if (!motion.on || !prev || !moved) return draw(final, 1);
    const ease = bezier(easeOut());
    const ms = motion.ms;
    const t0 = performance.now();
    const frame = (now: number) => {
      const k = Math.min(1, (now - t0) / ms);
      const e = ease(k);
      draw((id) => {
        const a = prev.pos.get(id);
        const b = final(id);
        return a ? { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e } : b;
      }, k < 1 ? e : 1);
      if (k < 1) raf.current = requestAnimationFrame(frame);
    };
    frame(t0);
  });
  useEffect(() => () => cancelAnimationFrame(raf.current), []);
}
