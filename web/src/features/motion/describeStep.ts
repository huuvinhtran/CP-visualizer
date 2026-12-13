// Dữ liệu cho dòng "Bước này": dòng vừa chạy (mũi tên xanh) đã làm gì, suy ra từ hai bước liền nhau
// của trace thật. Mọi giá trị ở đây có trong trace; giá trị trả về của hàm thì trace không ghi nên
// không nói tới.
import type { Json, Trace, VarValue } from "../../lib/types";
import { fmt, isRecord, prevValue, type VarPath } from "../../lib/trace";
import { planSeq } from "./planSeq";

export type Where = "end" | "front" | "top" | "in";

export type Item =
  | { kind: "start"; line: number }
  | { kind: "call"; call: string }
  | { kind: "return"; func: string; to: string }
  | { kind: "swap"; a: string; b: string }
  | { kind: "set"; target: string; from: string; to: string }
  | { kind: "init"; target: string; to: string }
  | { kind: "decl"; names: string }
  | { kind: "add"; name: string; value: string; where: Where }
  | { kind: "remove"; name: string; value: string; where: Where }
  | { kind: "many"; name: string; count: number }
  | { kind: "out"; text: string }
  | { kind: "none"; line: number }
  | { kind: "more"; count: number };

// Một dòng dưới thanh tua: quá chừng này thì gộp phần còn lại thành "và N thay đổi khác".
const MAX_ITEMS = 4;
const MAX_CELLS = 3;
const MAX_VALUE = 28;
const MAX_OUT = 32;
// Dòng chỉ có khai báo không khởi tạo (int u, v;) không sinh mã máy nên trace nhảy qua nó.
const MAX_SKIPPED_LINES = 4;
// Thêm/bớt nhiều phần tử trong một bước (vector(n, x), assign, sort): một mục cũ → mới đọc dễ hơn
// một chuỗi "thêm 0, thêm 0, thêm 0".
const MAX_PUSHES = 2;

const clip = (s: string, n = MAX_VALUE) => {
  const cs = [...s];
  return cs.length > n ? cs.slice(0, n - 1).join("") + "…" : s;
};
const key = (x: Json | undefined) => JSON.stringify(x ?? null);
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const word = (name: string) => new RegExp(`\\b${esc(name)}\\b`);

function show(x: Json | undefined, v?: VarValue): string {
  if (typeof x === "string" && v?.kind === "string") return clip(`"${x}"`);
  if (typeof x === "string" && v && /\bchar\b/.test(v.type) && [...x].length === 1) return `'${x}'`;
  return clip(fmt(x));
}

const showKey = (k: Json) => (typeof k === "string" ? `"${clip(k, MAX_VALUE - 2)}"` : show(k));

function quote(s: string): string {
  return clip(`"${s.replace(/\\/g, "\\\\").replace(/\n/g, "\\n").replace(/\t/g, "\\t")}"`, MAX_OUT);
}

function pathOf(changed: string): VarPath | null {
  if (changed.startsWith("g:")) return { scope: "g", name: changed.slice(2) };
  const parts = changed.split(":");
  const frame = Number(parts[0]);
  if (parts.length < 3 || !Number.isInteger(frame)) return null;
  return { scope: "l", frame, name: parts[parts.length - 1] };
}

const NOT_A_TYPE = /^\s*(?:return|delete|throw|goto|case|else|do|break|continue|co_return)\b/;

/** `name` được khai báo mà không khởi tạo ở dòng này và không được dùng tiếp trong dòng
 *  (int u, v; chứ không phải int x; cin >> x;): giá trị trace đọc được là rác của stack. */
export function declaresWithoutInit(src: string, name: string): boolean {
  const code = src.replace(/\/\/.*$/, "");
  const re = new RegExp(`\\b${esc(name)}\\b(?:\\s*\\[[^\\]]*\\])*\\s*[,;]`, "g");
  for (const m of code.matchAll(re)) {
    const at = m.index ?? 0;
    const start = Math.max(code.lastIndexOf(";", at - 1), code.lastIndexOf("{", at - 1), code.lastIndexOf("}", at - 1)) + 1;
    const head = code.slice(start, at);
    if (NOT_A_TYPE.test(head)) continue;
    if (!/^\s*(?:(?:const|static|unsigned|signed|long|short|register)\s+)*[A-Za-z_][\w:]*\s+[\w\s,*&]*$/.test(head)) continue;
    return !word(name).test(code.slice(at + m[0].length));
  }
  return false;
}

interface Ctx {
  ran: string;
  skipped: string[];
}

export function describeStep(trace: Trace, i: number): Item[] {
  const steps = trace.steps;
  const cur = steps[i];
  if (!cur) return [];
  if (i === 0) return [{ kind: "start", line: cur.line }];
  const prev = steps[i - 1];
  const lines = trace.code.split("\n");
  const sameFrame = prev.depth === cur.depth && prev.func === cur.func;
  const ctx: Ctx = {
    ran: lines[prev.line - 1] ?? "",
    skipped: sameFrame && cur.line > prev.line + 1 ? lines.slice(prev.line, Math.min(cur.line - 1, prev.line + MAX_SKIPPED_LINES)) : [],
  };
  const items: Item[] = [];
  const called = cur.depth > prev.depth;
  if (called) {
    const fr = cur.stack[cur.stack.length - 1];
    const args = Object.entries(fr?.locals ?? {})
      .filter(([, v]) => v.arg)
      .map(([k, v]) => `${k} = ${show(v.value, v)}`);
    items.push({ kind: "call", call: `${cur.func}(${args.join(", ")})` });
  } else if (cur.depth < prev.depth) items.push({ kind: "return", func: `${prev.func}()`, to: `${cur.func}()` });

  const groups: { at: number; items: Item[] }[] = [];
  for (const c of cur.changed ?? []) {
    const path = pathOf(c);
    if (!path || path.name.startsWith("__")) continue;
    // biến của frame vừa được gọi đã nằm trong "Gọi f(...)"
    if (called && path.scope === "l" && path.frame === cur.stack.length - 1) continue;
    const v = path.scope === "g" ? cur.globals[path.name] : cur.stack[path.frame]?.locals[path.name];
    if (!v) continue;
    const at = ctx.ran.search(word(path.name));
    groups.push({ at: at < 0 ? Infinity : at, items: describeVar(path.name, v, prevValue(steps, i, path), ctx) });
  }
  // theo thứ tự xuất hiện trong dòng code: cin >> n >> m báo n trước m
  groups.sort((x, y) => x.at - y.at);
  for (const g of groups) items.push(...g.items);
  mergeDecls(items);

  const a = prev.stdout_len;
  const b = cur.stdout_len;
  if (typeof a === "number" && typeof b === "number" && b > a) {
    const out = (trace.stdout ?? "").slice(a, b);
    if (out) items.push({ kind: "out", text: quote(out) });
  }
  if (!items.length) return [{ kind: "none", line: prev.line }];
  if (items.length > MAX_ITEMS) return [...items.slice(0, MAX_ITEMS - 1), { kind: "more", count: items.length - (MAX_ITEMS - 1) }];
  return items;
}

function mergeDecls(items: Item[]) {
  for (let i = items.length - 1; i > 0; i--) {
    const a = items[i - 1];
    const b = items[i];
    if (a.kind === "decl" && b.kind === "decl") items.splice(i - 1, 2, { kind: "decl", names: `${a.names}, ${b.names}` });
  }
}

function describeVar(name: string, v: VarValue, old: Json | undefined, ctx: Ctx): Item[] {
  const val = v.value;
  if (old === undefined) return newVar(name, v, ctx);
  if (v.kind === "map" && Array.isArray(val) && Array.isArray(old)) return capCells(name, mapDiff(name, old, val));
  if (v.kind === "struct" && isRecord(val) && isRecord(old)) {
    const fields = Object.keys(val).filter((f) => key(val[f]) !== key(old[f]));
    return capCells(name, fields.map((f) => ({ kind: "set", target: `${name}.${f}`, from: show(old[f]), to: show(val[f]) })));
  }
  if (Array.isArray(val) && Array.isArray(old)) {
    // Mảng C có kích thước cố định; mảng toàn cục bị engine cắt đuôi toàn 0 nên độ dài khác nhau chỉ
    // vì phần đuôi: phần thiếu là 0, không phải phần tử vừa được thêm vào.
    const cArray = v.kind === "array";
    if (cArray && /\[\d+\]\s*\[\d+\]$/.test(v.type)) return gridDiff(name, old, val, v);
    const nested = (v.kind === "array" || v.kind === "vector") && [...old, ...val].some(Array.isArray);
    if (nested) return nestedDiff(name, v.kind, old, val, cArray);
    if (cArray) {
      const n = Math.max(old.length, val.length);
      const z = zeroOf(v.type, val[0] ?? old[0]);
      return seqDiff(name, "array", pad(old, n, z), pad(val, n, z));
    }
    return seqDiff(name, v.kind, old, val);
  }
  return [{ kind: "set", target: name, from: show(old, v), to: show(val, v) }];
}

function newVar(name: string, v: VarValue, ctx: Ctx): Item[] {
  if (v.kind === "uninitialized" || v.kind === "error" || v.value === "?") return [];
  const scalar = v.kind === "scalar" || v.kind === "pointer";
  if (word(name).test(ctx.ran)) {
    if (scalar && declaresWithoutInit(ctx.ran, name)) return [{ kind: "decl", names: name }];
    return [{ kind: "init", target: name, to: show(v.value, v) }];
  }
  if (scalar && ctx.skipped.some((l) => declaresWithoutInit(l, name))) return [{ kind: "decl", names: name }];
  // không có trong dòng vừa chạy: biến vừa vào tầm nhìn chứ không phải do dòng này tạo ra
  return [];
}

function zeroOf(type: string, sample: Json | undefined): Json {
  if (/^(?:const )?bool\b/.test(type)) return false;
  if (typeof sample === "string") return "";
  if (Array.isArray(sample)) return [];
  return 0;
}

const pad = (xs: Json[], n: number, z: Json): Json[] => (xs.length >= n ? xs : [...xs, ...Array<Json>(n - xs.length).fill(z)]);

function capCells(name: string, items: Item[]): Item[] {
  return items.length > MAX_CELLS ? [{ kind: "many", name, count: items.length }] : items;
}

/** Mảng C 2 chiều, kể cả lưới char g[n][m] (mỗi hàng là một chuỗi tới ký tự NUL). */
function gridDiff(name: string, old: Json[], cur: Json[], v: VarValue): Item[] {
  const charGrid = /\bchar\b/.test(v.type);
  const rows = (g: Json[]): Json[][] => g.map((r) => (typeof r === "string" ? [...r] : Array.isArray(r) ? r : []));
  const og = rows(old);
  const ng = rows(cur);
  const z = charGrid ? "" : zeroOf(v.type, ng.flat()[0] ?? og.flat()[0]);
  const cell = (x: Json) => (charGrid ? `'${x}'` : show(x));
  const items: Item[] = [];
  const R = Math.max(og.length, ng.length);
  for (let r = 0; r < R; r++) {
    const C = Math.max(og[r]?.length ?? 0, ng[r]?.length ?? 0);
    for (let c = 0; c < C; c++) {
      const was = og[r]?.[c] ?? z;
      const now = ng[r]?.[c] ?? z;
      if (key(was) !== key(now)) items.push({ kind: "set", target: `${name}[${r}][${c}]`, from: cell(was), to: cell(now) });
    }
  }
  return capCells(name, items);
}

/** vector<vector<int>>, mảng các vector (adj[N]): mỗi hàng là một dãy riêng. */
function nestedDiff(name: string, kind: string, old: Json[], cur: Json[], cArray: boolean): Item[] {
  if (!cArray && old.length !== cur.length) return seqDiff(name, kind, old, cur);
  const n = Math.max(old.length, cur.length);
  const o = pad(old, n, []);
  const c = pad(cur, n, []);
  const items: Item[] = [];
  for (let r = 0; r < n; r++) {
    if (key(o[r]) === key(c[r])) continue;
    const a = o[r];
    const b = c[r];
    if (Array.isArray(a) && Array.isArray(b)) items.push(...seqDiff(`${name}[${r}]`, "vector", a, b));
    else items.push({ kind: "set", target: `${name}[${r}]`, from: show(a), to: show(b) });
  }
  return capCells(name, items);
}

function mapDiff(name: string, old: Json[], cur: Json[]): Item[] {
  const entries = (xs: Json[]) => new Map(xs.filter((p): p is Json[] => Array.isArray(p) && p.length === 2).map((p) => [key(p[0]), p]));
  const o = entries(old);
  const n = entries(cur);
  const items: Item[] = [];
  for (const [k, [kk, x]] of n) {
    const was = o.get(k);
    if (!was) items.push({ kind: "init", target: `${name}[${showKey(kk)}]`, to: show(x) });
    else if (key(was[1]) !== key(x)) items.push({ kind: "set", target: `${name}[${showKey(kk)}]`, from: show(was[1]), to: show(x) });
  }
  for (const [k, [kk]] of o) if (!n.has(k)) items.push({ kind: "remove", name, value: showKey(kk), where: "in" });
  return items;
}

const isPrefix = (a: string[], b: string[]) => a.length <= b.length && a.every((x, i) => x === b[i]);
const isSuffix = (a: string[], b: string[]) => a.length <= b.length && a.every((x, i) => x === b[b.length - a.length + i]);

function minus(a: Json[], b: Json[]): Json[] {
  const left = new Map<string, number>();
  for (const x of b) left.set(key(x), (left.get(key(x)) ?? 0) + 1);
  const out: Json[] = [];
  for (const x of a) {
    const c = left.get(key(x)) ?? 0;
    if (c > 0) left.set(key(x), c - 1);
    else out.push(x);
  }
  return out;
}

function seqDiff(name: string, kind: string, old: Json[], cur: Json[]): Item[] {
  const o = old.map(key);
  const n = cur.map(key);
  const whole: Item = { kind: "set", target: name, from: show(old), to: show(cur) };
  const add = (xs: Json[], where: Where): Item[] => (xs.length > MAX_PUSHES ? [whole] : xs.map((x) => ({ kind: "add", name, value: show(x), where })));
  const remove = (xs: Json[], where: Where): Item[] => (xs.length > MAX_PUSHES ? [whole] : xs.map((x) => ({ kind: "remove", name, value: show(x), where })));
  const unordered = kind === "set" || kind === "priority_queue";
  const positional = !unordered && kind !== "queue" && kind !== "stack";

  if (o.length === n.length && positional) {
    const plan = planSeq(old, cur);
    const moves = [...plan.moves];
    if (moves.length === 2 && !plan.written.length && !plan.added.length && moves[0][0] === moves[1][1] && moves[0][1] === moves[1][0]) {
      const [x, y] = [moves[0][0], moves[1][0]].sort((p, q) => p - q);
      return [{ kind: "swap", a: `${name}[${x}]`, b: `${name}[${y}]` }];
    }
    const cells = [...new Set([...plan.moves.keys(), ...plan.written, ...plan.added])].sort((p, q) => p - q);
    return capCells(
      name,
      cells.map((i) => ({ kind: "set", target: `${name}[${i}]`, from: show(old[i]), to: show(cur[i]) })),
    );
  }

  if (!unordered) {
    const end: Where = kind === "stack" ? "top" : "end";
    if (n.length > o.length) {
      if (isPrefix(o, n)) return add(cur.slice(o.length), end);
      if (positional && isSuffix(o, n)) return add(cur.slice(0, n.length - o.length), "front");
    }
    if (n.length < o.length) {
      const k = o.length - n.length;
      if (kind === "queue" && isSuffix(n, o)) return remove(old.slice(0, k), "front");
      if (kind !== "queue" && isPrefix(n, o)) return remove(old.slice(n.length), end);
      if (positional && isSuffix(n, o)) return remove(old.slice(0, k), "front");
    }
  }
  const removed = minus(old, cur);
  const added = minus(cur, old);
  if (removed.length + added.length > MAX_PUSHES) return [whole];
  if (removed.length || added.length) return [...remove(removed, "in"), ...add(added, "in")];
  return [whole];
}
