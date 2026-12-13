// Hook FLIP cho trình xem: ô của dãy, ô bất kỳ có data-cell, danh sách frame. Mỗi hook nhớ vị trí và
// nội dung của lần vẽ trước, nên đi lùi hay đi tới đều so với thứ đang hiện trên màn hình.
import { useLayoutEffect, useRef, type RefObject } from "react";
import type { Json } from "../../lib/types";
import { glide, leave, offsetIn, rise, type Pt } from "./flip";
import { planSeq, SHIFT_KINDS } from "./planSeq";
import { useStepMotion } from "./useStepMotion";

// Mảng rất dài (trace đọc tới 4096 phần tử) thì đo vị trí mỗi lần vẽ tốn hơn lợi ích của hoạt ảnh.
const MAX_CELLS = 256;
const MAX_RISE = 1500;
// Bản sao từng ô (để vẽ phần tử bị lấy ra) chỉ giữ cho dãy ngắn như hàng đợi BFS, stack.
const MAX_GHOST = 64;
const ARC_PX = 8;
const LEAVE_PX = 16;
const LEAVE_SHARE = 0.6;

interface CellSnap {
  at: Pt;
  w: number;
  h: number;
  node: HTMLElement;
}

interface SeqSnap {
  val: Json[];
  kind: string;
  pos: Pt[];
  cells: CellSnap[] | null;
  ptrs: Map<string, Pt>;
}

/** Dãy chuyển động theo kế hoạch của planSeq. Mảng/vector là các ô cố định nên chỉ giá trị trượt
 *  giữa các ô; hàng đợi, ngăn xếp, heap, set thì mỗi ô là một phần tử nên cả ô trượt, và phần tử bị
 *  lấy ra mờ dần về phía nó rời đi. Hai ô đổi chỗ đi hai cung ngược nhau. Nhãn con trỏ trượt theo ô. */
export function useSeqMotion(box: RefObject<HTMLElement | null>, val: Json[], copy: boolean, kind: string) {
  const motion = useStepMotion();
  const last = useRef<SeqSnap | null>(null);
  const ghosts = useRef<HTMLElement[]>([]);
  useLayoutEffect(() => {
    for (const g of ghosts.current) g.remove();
    ghosts.current = [];
    const root = box.current;
    if (!root || val.length > MAX_CELLS) {
      last.current = null;
      return;
    }
    const items = SHIFT_KINDS.has(kind);
    const cellEls = [...root.querySelectorAll<HTMLElement>(":scope > .cell")];
    const movers = items ? cellEls : cellEls.map((c) => c.querySelector<HTMLElement>(":scope > .cv") ?? c);
    const ptrEls = [...root.querySelectorAll<HTMLElement>("[data-ptr]")];
    const keep = (items || kind === "vector") && val.length <= MAX_GHOST;
    const snap: SeqSnap = {
      val,
      kind,
      pos: movers.map((el) => offsetIn(el, root)),
      // kích thước lấy từ getBoundingClientRect (số lẻ; transform của FLIP chỉ là dịch chuyển nên không
      // làm đổi kích thước): offsetWidth làm tròn xuống khiến chữ trong bản sao bị xuống dòng
      cells: keep
        ? cellEls.map((c) => {
            const r = c.getBoundingClientRect();
            return { at: offsetIn(c, root), w: r.width, h: r.height, node: c.cloneNode(true) as HTMLElement };
          })
        : null,
      ptrs: new Map(ptrEls.map((el) => [el.dataset.ptr!, offsetIn(el, root)])),
    };
    const prev = last.current;
    last.current = snap;
    if (!motion.on || !prev || prev.kind !== kind) return;
    const plan = planSeq(prev.val, val, copy);
    for (const [to, from] of plan.moves) {
      if (!movers[to] || !prev.pos[from]) continue;
      const swap = !plan.copied && plan.moves.get(from) === to;
      glide(movers[to], prev.pos[from], snap.pos[to], motion.ms, swap ? (from < to ? -ARC_PX : ARC_PX) : 0);
      // nhãn "đầu"/"đỉnh" thuộc về vị trí chứ không thuộc phần tử: phần tử vừa thành đầu hàng thì nhãn
      // hiện dần khi nó tới nơi, thay vì bay theo từ chỗ cũ
      const end = items ? movers[to].querySelector<HTMLElement>(":scope > .end") : null;
      if (end) rise(end, motion.ms, 0);
    }
    for (const i of [...plan.added, ...plan.written]) {
      const el = items ? cellEls[i] : movers[i];
      if (el) rise(el, motion.ms);
    }
    if (prev.cells) {
      const n = prev.val.length;
      for (const j of plan.removed) {
        const c = prev.cells[j];
        // mảng/vector: chỉ ô cuối biến mất (pop_back) mới là phần tử rời đi; ô bị ghi đè vẫn ở đó
        if (!c || (!items && j < val.length)) continue;
        const back = kind === "stack" || kind === "vector" ? j === n - 1 : j === n - 1 && j > 0;
        const [dx, dy] = back ? [LEAVE_PX, 0] : j === 0 ? [-LEAVE_PX, 0] : [0, -LEAVE_PX / 2];
        ghosts.current.push(leave(c.node, root, c.at, c, dx, dy, Math.round(motion.ms * LEAVE_SHARE)));
      }
    }
    for (const el of ptrEls) {
      const was = prev.ptrs.get(el.dataset.ptr!);
      if (was) glide(el, was, snap.ptrs.get(el.dataset.ptr!)!, motion.ms);
      else rise(el, motion.ms, 4);
    }
  });
}

/** Ô có data-cell đổi nội dung thì phần .cv bên trong trượt lên (bảng 2 chiều, map, struct, Fenwick). */
export function useRiseOnChange(box: RefObject<HTMLElement | null>) {
  const motion = useStepMotion();
  const last = useRef<Map<string, string> | null>(null);
  useLayoutEffect(() => {
    const root = box.current;
    if (!root) return;
    const els = root.querySelectorAll<HTMLElement>("[data-cell]");
    if (els.length > MAX_RISE) {
      last.current = null;
      return;
    }
    const now = new Map<string, string>();
    els.forEach((el) => now.set(el.dataset.cell!, el.textContent ?? ""));
    const prev = last.current;
    last.current = now;
    if (!motion.on || !prev) return;
    els.forEach((el) => {
      const was = prev.get(el.dataset.cell!);
      if (was !== undefined && was !== now.get(el.dataset.cell!)) rise(el.querySelector<HTMLElement>(".cv") ?? el, motion.ms);
    });
  });
}

/** Danh sách con trực tiếp có data-key (frame của call stack): chỉ chuyển động khi tập khoá đổi,
 *  tức có hàm được gọi hoặc trả về, không phải mỗi lần một frame cao thêm một dòng biến. */
export function useListMotion(box: RefObject<HTMLElement | null>) {
  const motion = useStepMotion();
  const last = useRef<Map<string, number> | null>(null);
  useLayoutEffect(() => {
    const root = box.current;
    if (!root) return;
    const els = [...root.querySelectorAll<HTMLElement>(":scope > [data-key]")];
    const now = new Map(els.map((el) => [el.dataset.key!, offsetIn(el, root).y]));
    const prev = last.current;
    last.current = now;
    if (!motion.on || !prev) return;
    if (now.size === prev.size && [...now.keys()].every((k) => prev.has(k))) return;
    for (const el of els) {
      const was = prev.get(el.dataset.key!);
      if (was === undefined) rise(el, motion.ms, -8);
      else glide(el, { x: 0, y: was }, { x: 0, y: now.get(el.dataset.key!)! }, motion.ms);
    }
  });
}
