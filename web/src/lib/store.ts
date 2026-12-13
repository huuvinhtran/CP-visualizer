// Trạng thái của trình xem trace (Zustand). Mỗi trang (editor / link chia sẻ) nạp một trace.
import { create } from "zustand";
import type { Detection, RunView, Trace } from "./types";
import { clamp, indexNames, semanticHints, type SemanticHints } from "./trace";

export const SPEEDS = [1200, 700, 400, 200, 80]; // ms mỗi bước

interface ViewerState {
  trace: Trace | null;
  run: RunView | null;
  detection: Detection | null;
  hints: SemanticHints;
  indexNames: Map<string, Set<string>>;
  step: number;
  /** bước trước khi tới bước hiện tại bằng một lần "đi" (để biết là bước đơn → đọc ARIA) */
  single: boolean;
  /** bước đang hiện ngay trước lần đi gần nhất: hoạt ảnh chỉ chạy khi hai bước liền nhau */
  from: number;
  /** ms giữa hai lần đi gần nhất (giữ phím mũi tên là tua, không có hoạt ảnh) */
  gap: number;
  playing: boolean;
  speed: number; // chỉ số trong SPEEDS
  predict: boolean;
  guesses: number;
  correct: number;
  evidenceLines: number[];
  load: (trace: Trace | null, run: RunView | null, step?: number) => void;
  clear: () => void;
  go: (i: number, single?: boolean) => void;
  setPlaying: (p: boolean) => void;
  setSpeed: (s: number) => void;
  setPredict: (p: boolean) => void;
  guess: (ok: boolean) => void;
  setEvidence: (lines: number[]) => void;
}

let lastGo = -Infinity;

export const useViewer = create<ViewerState>((set, get) => ({
  trace: null,
  run: null,
  detection: null,
  hints: {},
  indexNames: new Map(),
  step: 0,
  single: false,
  from: 0,
  gap: Infinity,
  playing: false,
  speed: 2,
  predict: false,
  guesses: 0,
  correct: 0,
  evidenceLines: [],
  load: (trace, run, step = 0) => {
    const detection = run?.techniques ?? null;
    const n = trace?.steps.length ?? 0;
    const at = n ? clamp(step, 0, n - 1) : 0;
    set({
      trace,
      run,
      detection,
      hints: trace ? semanticHints(trace.code, detection) : {},
      indexNames: trace ? indexNames(trace.code) : new Map(),
      step: at,
      from: at,
      single: false,
      playing: false,
      guesses: 0,
      correct: 0,
    });
  },
  clear: () => set({ trace: null, run: null, detection: null, hints: {}, step: 0, from: 0, playing: false }),
  go: (i, single = false) => {
    const n = get().trace?.steps.length ?? 0;
    if (!n) return;
    const now = performance.now();
    set({ step: clamp(i, 0, n - 1), single, from: get().step, gap: now - lastGo });
    lastGo = now;
  },
  setPlaying: (playing) => set({ playing }),
  setSpeed: (speed) => set({ speed: clamp(speed, 0, SPEEDS.length - 1) }),
  setPredict: (predict) => set({ predict, playing: predict ? false : get().playing }),
  guess: (ok) => set((s) => ({ guesses: s.guesses + 1, correct: s.correct + (ok ? 1 : 0) })),
  setEvidence: (evidenceLines) => set({ evidenceLines }),
}));
