// Tiện ích đọc trace: giá trị bước trước, điều hướng trace dài, gợi ý hình ngữ nghĩa.
import type { Detection, Json, Step, Trace } from "./types";

export const clamp = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));

/** `?step=N` trong URL là input không tin cậy: chỉ nhận số nguyên, kẹp vào [0, n−1]. */
export function parseStepParam(raw: string | null, n: number): number {
  if (!raw || !/^\d{1,9}$/.test(raw) || n <= 0) return 0;
  return clamp(parseInt(raw, 10) - 1, 0, n - 1); // URL đếm từ 1 cho dễ đọc
}

export const same = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b);

export type VarPath = { scope: "g"; name: string } | { scope: "l"; frame: number; name: string };

/** Giá trị của biến ở bước trước (undefined nếu frame đã khác hàm hoặc chưa tồn tại).
 *  So frame theo độ sâu tuyệt đối: stack sâu chỉ giữ 40 frame trong cùng nên chỉ số trong
 *  stack dịch đi mỗi lần gọi đệ quy. */
export function prevValue(steps: Step[], cur: number, p: VarPath): Json | undefined {
  if (cur <= 0) return undefined;
  const prev = steps[cur - 1];
  const now = steps[cur];
  if (p.scope === "g") return prev.globals[p.name]?.value;
  const absDepth = now.depth - now.stack.length + p.frame;
  const pf = prev.stack[absDepth - (prev.depth - prev.stack.length)];
  const nf = now.stack[p.frame];
  if (!pf || !nf || pf.func !== nf.func) return undefined;
  return pf.locals[p.name]?.value;
}

/** Khoá "đổi giá trị" ổn định giữa các bước: g:<tên> hoặc <hàm>:<tên>. */
export function changeKey(p: VarPath, steps: Step[], cur: number): string {
  if (p.scope === "g") return `g:${p.name}`;
  return `${steps[cur].stack[p.frame]?.func ?? "?"}:${p.name}`;
}

function changedAt(step: Step, key: string): boolean {
  const ch = step.changed;
  if (!ch) return false;
  if (key.startsWith("g:")) return ch.includes(key);
  return ch.some((c) => {
    const m = /^\d+:(.*)$/.exec(c);
    return !!m && m[1] === key;
  });
}

/** Bước kế tiếp (dir = 1) hoặc trước đó (dir = −1) mà biến `key` đổi giá trị. */
export function findChange(steps: Step[], from: number, key: string, dir: 1 | -1): number | null {
  for (let i = from + dir; i >= 0 && i < steps.length; i += dir) if (changedAt(steps[i], key)) return i;
  return null;
}

/** Lần thực thi kế tiếp/trước đó của một dòng. */
export function findLine(steps: Step[], from: number, line: number, dir: 1 | -1): number | null {
  for (let i = from + dir; i >= 0 && i < steps.length; i += dir) if (steps[i].line === line) return i;
  return null;
}

/** Các bước vào hàm (độ sâu tăng): vạch trên thanh tua. */
export function callMarks(steps: Step[], max = 400): { step: number; func: string }[] {
  const out: { step: number; func: string }[] = [];
  for (let i = 1; i < steps.length && out.length < max; i++)
    if (steps[i].depth > steps[i - 1].depth) out.push({ step: i, func: steps[i].func });
  return out;
}

/** Số lần chạy mỗi dòng tới bước `cur` (đếm trước một lần cho cả trace). */
export function lineHits(steps: Step[]): Map<number, number> {
  const m = new Map<number, number>();
  for (const s of steps) m.set(s.line, (m.get(s.line) ?? 0) + 1);
  return m;
}

export function stdoutAt(trace: Trace, cur: number): string {
  const out = trace.stdout ?? "";
  const len = trace.steps[cur]?.stdout_len;
  return typeof len === "number" ? out.slice(0, len) : out;
}

// ---------------------------------------------------------------- hình ngữ nghĩa

export interface SemanticHints {
  segment_tree?: string;
  segment_base?: 0 | 1; // build(1, 0, n-1) hay build(1, 1, n)
  dsu?: string;
  fenwick?: string;
}

function stripComments(code: string): string {
  // đủ cho gợi ý (không cần chính xác như engine): bỏ // ... và /* ... */
  return code.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/\/\/[^\n]*/g, "");
}

/** Tìm tên mảng ứng với cấu trúc dữ liệu (cùng ý với .claude/skills/.../build_viewer.py). */
export function semanticHints(code: string, det: Detection | null): SemanticHints {
  const ids = new Set((det?.techniques ?? []).map((t) => t.id));
  const clean = stripComments(code.slice(0, 65536));
  const h: SemanticHints = {};
  if (ids.has("segment_tree")) {
    const m = /\b(\w+)\s*\[\s*(?:4\s*\*\s*\w+|\w+\s*\*\s*4)\s*(?:\+\s*\d+\s*)?\]/.exec(clean);
    if (m) h.segment_tree = m[1];
    const b = /\bbuild\w*\s*\(\s*1\s*,\s*([01])\s*,/.exec(clean);
    if (b) h.segment_base = b[1] === "0" ? 0 : 1;
  }
  if (ids.has("dsu")) {
    const m =
      /return\s+(\w+)\s*\[\s*(\w+)\s*\]\s*==\s*\2/.exec(clean) ??
      /(\w+)\s*\[\s*(\w+)\s*\]\s*=\s*\w+\s*\(\s*\1\s*\[\s*\2\s*\]\s*\)/.exec(clean);
    if (m) h.dsu = m[1];
  }
  if (ids.has("fenwick")) {
    const m = /\+=\s*\(?\s*\w+\s*&\s*\(?-\s*\w+\s*\)?\s*\)?\s*\)?\s*\{?\s*(\w+)\s*\[/.exec(clean);
    if (m) h.fenwick = m[1];
  }
  return h;
}

export const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** Biến số nguyên ở frame trong cùng, theo thứ tự tên ưu tiên. */
export function innermostInt(step: Step, names: string[]): number | null {
  const fr = step.stack[step.stack.length - 1];
  if (!fr) return null;
  for (const n of names) {
    const v = fr.locals[n]?.value;
    if (isNum(v)) return v;
  }
  return null;
}

/** Mảng 2 chiều nhỏ (vd. dp[i][j], grid): list các list số/chuỗi. */
export function is2D(v: Json): v is Json[][] {
  return Array.isArray(v) && v.length > 0 && v.every((r) => Array.isArray(r)) && v.some((r) => (r as Json[]).length > 0);
}

export function fmt(v: Json | undefined): string {
  if (v === undefined) return "";
  if (v === null) return "null";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (Array.isArray(v)) return "[" + v.map(fmt).join(", ") + "]";
  if (typeof v === "object") return "{" + Object.entries(v).map(([k, x]) => `${k}: ${fmt(x)}`).join(", ") + "}";
  return String(v);
}

export function isRecord(v: Json | undefined): v is { [k: string]: Json } {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

/** Tên biến dùng làm chỉ số trực tiếp cho từng mảng trong code: a[i], dp[j - 1] → {a: {i}, dp: {j}}.
 *  Dùng để chỉ vẽ mũi tên chỉ số i/j/... trên đúng mảng mà code thật sự đánh chỉ số bằng nó. */
export function indexNames(code: string): Map<string, Set<string>> {
  const m = new Map<string, Set<string>>();
  const re = /\b([A-Za-z_]\w*)\s*\[\s*([A-Za-z_]\w*)\s*(?=[\]+\-])/g;
  for (const x of stripComments(code.slice(0, 65536)).matchAll(re)) {
    if (!m.has(x[1])) m.set(x[1], new Set());
    m.get(x[1])!.add(x[2]);
  }
  // chỉ số thứ hai của mảng 2 chiều: dp[i][j]
  const re2 = /\b([A-Za-z_]\w*)\s*\[[^\[\]\n]{1,40}\]\s*\[\s*([A-Za-z_]\w*)\s*(?=[\]+\-])/g;
  for (const x of stripComments(code.slice(0, 65536)).matchAll(re2)) {
    if (!m.has(x[1])) m.set(x[1], new Set());
    m.get(x[1])!.add(x[2]);
  }
  return m;
}
