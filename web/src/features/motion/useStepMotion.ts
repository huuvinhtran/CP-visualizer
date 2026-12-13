// Khi nào một lần đổi bước được có hoạt ảnh (spec 008, tiêu chí 1 và 2).
import { useSyncExternalStore } from "react";
import { SPEEDS, useViewer } from "../../lib/store";

const REDUCE = "(prefers-reduced-motion: reduce)";
// Giá trị đổi chỗ là nội dung chính của bước nên dùng nấc dài nhất của Hallmark (--dur-long 420 ms):
// với 220 ms, đường cong ease-out đi hết 90% quãng trong chưa tới 100 ms và mắt chỉ thấy một cái
// nháy. Khi tự chạy, hoạt ảnh phải xong trước bước sau, nếu không các bước chồng lên nhau.
const MAX_MS = 420;
const SHARE_OF_TICK = 0.6;
// Giữ phím → (bàn phím lặp ~30 lần/giây) là đang tua: đổi ngay, không bắt đầu lại hoạt ảnh mỗi 33 ms.
const MIN_GAP_MS = 90;

export interface StepMotion {
  on: boolean;
  ms: number;
}

export function stepMotion(step: number, from: number, single: boolean, playing: boolean, speed: number, reduced: boolean, gap = Infinity): StepMotion {
  const d = step - from;
  const on = !reduced && (d === 1 || d === -1) && (playing || (single && gap >= MIN_GAP_MS));
  const tick = SPEEDS[speed] ?? SPEEDS[0];
  return { on, ms: playing ? Math.min(MAX_MS, Math.round(tick * SHARE_OF_TICK)) : MAX_MS };
}

function subscribe(cb: () => void) {
  const m = window.matchMedia(REDUCE);
  m.addEventListener("change", cb);
  return () => m.removeEventListener("change", cb);
}

export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, () => window.matchMedia(REDUCE).matches, () => true);
}

export function useStepMotion(): StepMotion {
  const reduced = useReducedMotion();
  const step = useViewer((s) => s.step);
  const from = useViewer((s) => s.from);
  const single = useViewer((s) => s.single);
  const playing = useViewer((s) => s.playing);
  const speed = useViewer((s) => s.speed);
  const gap = useViewer((s) => s.gap);
  return stepMotion(step, from, single, playing, speed, reduced, gap);
}
