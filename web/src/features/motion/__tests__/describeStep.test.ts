import { describe, expect, it } from "vitest";
import { describeStep } from "../describeStep";
import type { Frame, Json, Step, Trace, VarValue } from "../../../lib/types";

const val = (value: Json, kind = "scalar", type = "int", extra: Partial<VarValue> = {}): VarValue => ({ type, value, kind, ...extra });
const frame = (func: string, locals: Record<string, VarValue>, line = 1): Frame => ({ func, line, locals });
const step = (line: number, stack: Frame[], changed: string[] = [], globals: Record<string, VarValue> = {}, stdout_len?: number): Step => ({
  step: 0, line, func: stack[stack.length - 1].func, depth: stack.length, stack, globals, changed, stdout_len,
});
const trace = (steps: Step[], stdout = "", code = ""): Trace => ({
  version: 1, code, input: "", status: "finished", error: null, exit_code: 0, stopped_line: null, stdout, stdout_truncated: false,
  steps: steps.map((s, i) => ({ ...s, step: i })),
});
const two = (a: Step, b: Step, stdout = "", code = "") => describeStep(trace([a, b], stdout, code), 1);
const lines = (...xs: [number, string][]) => {
  const out: string[] = [];
  for (const [n, src] of xs) out[n - 1] = src;
  return Array.from(out, (x) => x ?? "").join("\n");
};

describe("describeStep", () => {
  it("bước đầu: chương trình bắt đầu ở dòng nào", () => {
    expect(describeStep(trace([step(5, [frame("main", {})])]), 0)).toEqual([{ kind: "start", line: 5 }]);
  });

  it("đổi chỗ hai ô của mảng", () => {
    const a = (x: number[]) => frame("main", { a: val(x, "vector", "std::vector<int>") });
    expect(two(step(14, [a([5, 1, 4])]), step(15, [a([1, 5, 4])], ["0:main:a"]))).toEqual([{ kind: "swap", a: "a[0]", b: "a[1]" }]);
  });

  it("ghi biến và ghi một ô: giá trị cũ → mới", () => {
    const f = (sum: number, d: number[]) => frame("main", { sum: val(sum), d: val(d, "array", "int [3]") });
    expect(two(step(7, [f(3, [0, 0, 0])]), step(8, [f(7, [0, 4, 0])], ["0:main:sum", "0:main:d"]))).toEqual([
      { kind: "set", target: "sum", from: "3", to: "7" },
      { kind: "set", target: "d[1]", from: "0", to: "4" },
    ]);
  });

  it("biến mới có giá trị thì báo tạo, biến chưa khởi tạo thì bỏ qua", () => {
    const before = step(3, [frame("main", {})]);
    const after = step(4, [frame("main", { x: val(5), y: val("?", "uninitialized") })], ["0:main:x", "0:main:y"]);
    expect(two(before, after, "", lines([3, "    int x = 5, y;"]))).toEqual([{ kind: "init", target: "x", to: "5" }]);
  });

  it("khai báo không khởi tạo: không đọc giá trị rác", () => {
    const before = step(11, [frame("main", { i: val(0) })]);
    const after = step(13, [frame("main", { i: val(0), u: val(-135871592), v: val(-19968) })], ["0:main:u", "0:main:v"]);
    const code = lines([11, "    for (int i = 0; i < m; i++) {"], [12, "        int u, v;"], [13, "        cin >> u >> v;"]);
    expect(two(before, after, "", code)).toEqual([{ kind: "decl", names: "u, v" }]);
    const read = step(6, [frame("main", { x: val(7) })], ["0:main:x"]);
    expect(two(step(5, [frame("main", {})]), read, "", lines([5, "    int x; cin >> x;"]))).toEqual([{ kind: "init", target: "x", to: "7" }]);
  });

  it("biến vừa vào tầm nhìn mà dòng vừa chạy không nhắc tới: không báo", () => {
    const after = step(15, [frame("build", { mid: val(0) })], ["0:build:mid"]);
    const code = lines([10, "    if (l == r) { tree[id] = a[l]; return; }"], [11, "    int mid = (l + r) / 2;"]);
    expect(two(step(10, [frame("build", {})]), after, "", code)).toEqual([{ kind: "none", line: 10 }]);
  });

  it("theo thứ tự trong dòng code", () => {
    const f = (n: number, m: number) => frame("main", { n: val(n), m: val(m) });
    expect(two(step(10, [f(0, 0)]), step(11, [f(4, 5)], ["0:main:m", "0:main:n"]), "", lines([10, "    cin >> n >> m;"]))).toEqual([
      { kind: "set", target: "n", from: "0", to: "4" },
      { kind: "set", target: "m", from: "0", to: "5" },
    ]);
  });

  it("mảng toàn cục bị cắt đuôi 0: ghi ô chứ không phải thêm phần tử", () => {
    const g = (x: number[]) => ({ memo: val(x, "array", "long long [50]", { size: 50 }) });
    const m = frame("main", {});
    expect(two(step(9, [m], [], g([])), step(10, [m], ["g:memo"], g([0, 0, 1])))).toEqual([{ kind: "set", target: "memo[2]", from: "0", to: "1" }]);
    const adj = (x: Json[]) => ({ adj: val(x, "array", "std::vector<std::pair<int, int>> [1005]", { size: 1005 }) });
    expect(two(step(14, [m], [], adj([])), step(15, [m], ["g:adj"], adj([[], [[2, 5]]])))).toEqual([{ kind: "add", name: "adj[1]", value: "[2, 5]", where: "end" }]);
    const dp = (x: Json[]) => ({ dp: val(x, "array", "int [8][8]", { size: 8 }) });
    expect(two(step(12, [m], [], dp([[], [0, 0, 0, 0, 1]])), step(13, [m], ["g:dp"], dp([[], [0, 0, 0, 0, 1, 1]])))).toEqual([{ kind: "set", target: "dp[1][5]", from: "0", to: "1" }]);
  });

  it("khởi tạo cả vector trong một bước: một mục cũ → mới", () => {
    const v = (x: number[]) => frame("main", { dist: val(x, "vector", "std::vector<long long>") });
    expect(two(step(17, [v([])]), step(18, [v([9, 9, 9, 9])], ["0:main:dist"]))).toEqual([{ kind: "set", target: "dist", from: "[]", to: "[9, 9, 9, 9]" }]);
  });

  it("gọi hàm kèm đối số, không lặp lại biến của frame mới", () => {
    const main = frame("main", { n: val(3) });
    const callee = frame("fib", { n: val(2, "scalar", "int", { arg: true }), memo: val(true, "scalar", "bool", { arg: true }) });
    expect(two(step(9, [main]), step(3, [main, callee], ["1:fib:n", "1:fib:memo"]))).toEqual([{ kind: "call", call: "fib(n = 2, memo = true)" }]);
  });

  it("ra khỏi hàm", () => {
    const main = frame("main", {});
    expect(two(step(5, [main, frame("dfs", {})]), step(12, [main]))).toEqual([{ kind: "return", func: "dfs()", to: "main()" }]);
  });

  it("queue: thêm vào cuối, lấy ra ở đầu", () => {
    const q = (x: Json[]) => frame("main", { q: val(x, "queue", "std::queue<std::pair<int, int>>") });
    expect(two(step(15, [q([[0, 0]])]), step(16, [q([[0, 0], [1, 0]])], ["0:main:q"]))).toEqual([{ kind: "add", name: "q", value: "[1, 0]", where: "end" }]);
    expect(two(step(19, [q([[0, 0], [1, 0]])]), step(20, [q([[1, 0]])], ["0:main:q"]))).toEqual([{ kind: "remove", name: "q", value: "[0, 0]", where: "front" }]);
    expect(two(step(19, [q([[1, 0]])]), step(20, [q([])], ["0:main:q"]))).toEqual([{ kind: "remove", name: "q", value: "[1, 0]", where: "front" }]);
  });

  it("stack: đẩy lên và lấy khỏi đỉnh", () => {
    const s = (x: number[]) => frame("main", { st: val(x, "stack", "std::stack<int>") });
    expect(two(step(5, [s([1])]), step(6, [s([1, 2])], ["0:main:st"]))).toEqual([{ kind: "add", name: "st", value: "2", where: "top" }]);
    expect(two(step(6, [s([1, 2])]), step(7, [s([1])], ["0:main:st"]))).toEqual([{ kind: "remove", name: "st", value: "2", where: "top" }]);
  });

  it("priority_queue và set: theo nội dung, không theo vị trí", () => {
    const pq = (x: Json[]) => frame("main", { pq: val(x, "priority_queue", "std::priority_queue<int>") });
    expect(two(step(5, [pq([[1, 0], [3, 2]])]), step(6, [pq([[1, 0], [2, 3], [3, 2]])], ["0:main:pq"]))).toEqual([{ kind: "add", name: "pq", value: "[2, 3]", where: "in" }]);
    expect(two(step(6, [pq([[1, 0], [2, 3]])]), step(7, [pq([[2, 3]])], ["0:main:pq"]))).toEqual([{ kind: "remove", name: "pq", value: "[1, 0]", where: "in" }]);
  });

  it("vector push_back", () => {
    const v = (x: number[]) => frame("main", { v: val(x, "vector", "std::vector<int>") });
    expect(two(step(5, [v([4])]), step(6, [v([4, 9])], ["0:main:v"]))).toEqual([{ kind: "add", name: "v", value: "9", where: "end" }]);
  });

  it("map: khoá mới và giá trị đổi", () => {
    const m = (x: Json[]) => ({ cnt: val(x, "map", "std::map<std::string, int>") });
    expect(two(step(5, [frame("main", {})], [], m([["a", 1]])), step(6, [frame("main", {})], ["g:cnt"], m([["a", 2], ["b", 1]])))).toEqual([
      { kind: "set", target: 'cnt["a"]', from: "1", to: "2" },
      { kind: "init", target: 'cnt["b"]', to: "1" },
    ]);
  });

  it("bảng 2 chiều và lưới ký tự", () => {
    const dp = (x: number[][]) => ({ dp: val(x, "array", "int [2][3]") });
    expect(two(step(5, [frame("main", {})], [], dp([[0, 0, 0], [0, 0, 0]])), step(6, [frame("main", {})], ["g:dp"], dp([[0, 0, 0], [0, 0, 3]])))).toEqual([
      { kind: "set", target: "dp[1][2]", from: "0", to: "3" },
    ]);
    const g = (rows: string[]) => ({ g: val(rows, "array", "char [2][4]") });
    expect(two(step(5, [frame("main", {})], [], g(["..#", "..."])), step(6, [frame("main", {})], ["g:g"], g([".x#", "..."])))).toEqual([
      { kind: "set", target: "g[0][1]", from: "'.'", to: "'x'" },
    ]);
  });

  it("struct: trường đổi", () => {
    const p = (x: number) => frame("main", { p: val({ x, y: 1 }, "struct", "Point") });
    expect(two(step(5, [p(1)]), step(6, [p(2)], ["0:main:p"]))).toEqual([{ kind: "set", target: "p.x", from: "1", to: "2" }]);
  });

  it("in ra stdout của bước", () => {
    const m = frame("main", {});
    expect(two(step(20, [m], [], {}, 0), step(21, [m], [], {}, 2), "3\n")).toEqual([{ kind: "out", text: '"3\\n"' }]);
  });

  it("không đổi gì: nói dòng vừa chạy", () => {
    const m = frame("main", { i: val(1) });
    expect(two(step(13, [m]), step(14, [m]))).toEqual([{ kind: "none", line: 13 }]);
  });

  it("sắp xếp cả mảng trong một bước: gộp thành số ô đổi", () => {
    const a = (x: number[]) => frame("main", { a: val(x, "vector", "std::vector<int>") });
    expect(two(step(5, [a([5, 4, 3, 2, 1])]), step(6, [a([1, 2, 3, 4, 5])], ["0:main:a"]))).toEqual([{ kind: "many", name: "a", count: 4 }]);
  });

  it("nhiều thay đổi: 3 mục và phần còn lại", () => {
    const f = (k: number) => frame("main", { a: val(k), b: val(k), c: val(k), d: val(k), e: val(k) });
    const out = two(step(5, [f(0)]), step(6, [f(1)], ["0:main:a", "0:main:b", "0:main:c", "0:main:d", "0:main:e"]));
    expect(out).toHaveLength(4);
    expect(out[3]).toEqual({ kind: "more", count: 2 });
  });

  it("chuỗi và ký tự giữ dấu nháy, giá trị dài bị cắt", () => {
    const f = (s: string, c: string) => frame("main", { s: val(s, "string", "std::string"), c: val(c, "scalar", "char") });
    const out = two(step(5, [f("ab", "x")]), step(6, [f("a".repeat(40), "y")], ["0:main:s", "0:main:c"]));
    expect(out[0]).toMatchObject({ kind: "set", target: "s", from: '"ab"' });
    expect((out[0] as { to: string }).to.endsWith("…")).toBe(true);
    expect(out[1]).toEqual({ kind: "set", target: "c", from: "'x'", to: "'y'" });
  });
});
