// Công cụ hoạt ảnh dùng chung: FLIP bằng Web Animations API, chỉ transform và opacity.
const FALLBACK_OUT = "cubic-bezier(0.22, 1, 0.36, 1)";
const FALLBACK_IN = "cubic-bezier(0.55, 0, 1, 0.45)";
const curves = new Map<string, string>();

function token(name: string, fallback: string): string {
  let v = curves.get(name);
  if (v === undefined) {
    v = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
    curves.set(name, v);
  }
  return v;
}

/** Cùng đường cong với CSS: token --ease-out (đi vào) và --ease-in (đi ra) ở :root của styles.css. */
export const easeOut = () => token("--ease-out", FALLBACK_OUT);
export const easeIn = () => token("--ease-in", FALLBACK_IN);

export interface Pt {
  x: number;
  y: number;
}

/** Toạ độ theo offsetLeft/offsetTop tới `root` (phải là phần tử có position): không bị lệch bởi
 *  transform của hoạt ảnh đang chạy hay vị trí cuộn, khác getBoundingClientRect. */
export function offsetIn(el: HTMLElement, root: HTMLElement): Pt {
  let x = 0;
  let y = 0;
  let n: HTMLElement | null = el;
  while (n && n !== root) {
    x += n.offsetLeft;
    y += n.offsetTop;
    n = n.offsetParent as HTMLElement | null;
  }
  return { x, y };
}

export function stop(el: Element) {
  for (const a of el.getAnimations()) a.cancel();
}

/** Trượt từ vị trí cũ về chỗ mới. `arc` khác 0 thì đi theo cung parabol lệch `arc` px ở giữa
 *  đường: hai giá trị đổi chỗ đi hai cung ngược nhau nên không đè lên nhau lúc gặp. */
export function glide(el: HTMLElement, from: Pt, to: Pt, ms: number, arc = 0) {
  stop(el);
  const dx = from.x - to.x;
  const dy = from.y - to.y;
  if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return;
  const frames = arc
    ? [0, 0.25, 0.5, 0.75, 1].map((k) => ({ offset: k, transform: k === 1 ? "none" : `translate(${dx * (1 - k)}px, ${dy * (1 - k) + 4 * arc * k * (1 - k)}px)` }))
    : [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }];
  el.animate(frames, { duration: ms, easing: easeOut() });
}

/** Bản sao của ô vừa bị lấy ra, đặt đúng chỗ cũ rồi mờ đi theo hướng (dx, dy) và tự gỡ. */
export function leave(ghost: HTMLElement, root: HTMLElement, at: Pt, size: { w: number; h: number }, dx: number, dy: number, ms: number) {
  ghost.removeAttribute("data-ptr");
  for (const n of ghost.querySelectorAll("[data-ptr]")) n.removeAttribute("data-ptr");
  ghost.classList.add("ghost");
  ghost.setAttribute("aria-hidden", "true");
  // nằm trên ô đang trượt tới chỗ trống và mờ đi ngay từ đầu: nếu bị ô sau đè lên thì trông như bị che chứ không phải bị lấy ra
  Object.assign(ghost.style, { position: "absolute", left: `${at.x}px`, top: `${at.y}px`, width: `${size.w}px`, height: `${size.h}px`, margin: "0", pointerEvents: "none", whiteSpace: "nowrap", zIndex: "1" });
  root.prepend(ghost);
  const fade = ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, easing: easeOut(), fill: "forwards" });
  ghost.animate([{ transform: "none" }, { transform: `translate(${dx}px, ${dy}px)` }], { duration: ms, easing: easeIn(), fill: "forwards" });
  fade.onfinish = fade.oncancel = () => ghost.remove();
  return ghost;
}

export function rise(el: HTMLElement, ms: number, dy = 6) {
  stop(el);
  el.animate([{ opacity: 0, transform: `translateY(${dy}px)` }, { opacity: 1, transform: "none" }], { duration: ms, easing: easeOut() });
}

/** cubic-bezier(x1, y1, x2, y2) → t ↦ tiến độ, cho hoạt ảnh vẽ bằng requestAnimationFrame (cây SVG). */
export function bezier(css: string): (t: number) => number {
  const m = /cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)/.exec(css);
  if (!m) return (t) => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
  const [x1, y1, x2, y2] = m.slice(1).map(Number);
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const X = (s: number) => ((ax * s + bx) * s + cx) * s;
  const Y = (s: number) => ((ay * s + by) * s + cy) * s;
  return (t) => {
    if (t <= 0) return 0;
    if (t >= 1) return 1;
    let lo = 0, hi = 1, s = t;
    for (let i = 0; i < 40; i++) {
      if (X(s) < t) lo = s;
      else hi = s;
      s = (lo + hi) / 2;
    }
    return Y(s);
  };
}
