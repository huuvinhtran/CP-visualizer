import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, test } from "vitest";
import { callMarks, findChange, findLine, fmt, parseStepParam, prevValue, semanticHints } from "../lib/trace";
import { abortReason, parseGccErrors, signalOf } from "../lib/diagnostics";
import type { Step } from "../lib/types";

const step = (i: number, line: number, depth: number, changed: string[] = []): Step => ({
  step: i, line, func: depth > 1 ? "f" : "main", depth, stack: [], globals: {}, changed,
});

describe("parseStepParam (URL là input không tin cậy)", () => {
  it("đếm từ 1 và kẹp vào [0, n−1]", () => {
    expect(parseStepParam("1", 10)).toBe(0);
    expect(parseStepParam("10", 10)).toBe(9);
    expect(parseStepParam("999999", 10)).toBe(9);
    expect(parseStepParam("0", 10)).toBe(0);
  });
  it("bỏ qua giá trị lạ", () => {
    for (const bad of [null, "", "-3", "1e5", "abc", "3.5", "9".repeat(30)]) expect(parseStepParam(bad, 10)).toBe(0);
    expect(parseStepParam("5", 0)).toBe(0);
  });
});

describe("điều hướng trace", () => {
  const steps = [step(0, 3, 1), step(1, 4, 1, ["g:a"]), step(2, 9, 2, ["1:f:x"]), step(3, 4, 1), step(4, 9, 2, ["1:f:x", "g:a"])];
  it("lần đổi kế tiếp / trước đó của biến", () => {
    expect(findChange(steps, 0, "g:a", 1)).toBe(1);
    expect(findChange(steps, 1, "g:a", 1)).toBe(4);
    expect(findChange(steps, 4, "g:a", -1)).toBe(1);
    expect(findChange(steps, 0, "f:x", 1)).toBe(2);
    expect(findChange(steps, 4, "f:x", 1)).toBeNull();
  });
  it("lần thực thi kế tiếp của dòng", () => {
    expect(findLine(steps, 1, 4, 1)).toBe(3);
    expect(findLine(steps, 3, 4, -1)).toBe(1);
    expect(findLine(steps, 0, 42, 1)).toBeNull();
  });
  it("vạch lời gọi hàm", () => {
    expect(callMarks(steps).map((m) => m.step)).toEqual([2, 4]);
  });
});

describe("semanticHints", () => {
  const det = (...ids: string[]) => ({ techniques: ids.map((id) => ({ id, name: id, group: "", level: "L3", evidence: [] })) });
  it("segment tree + gốc chỉ số", () => {
    const code = "long long tree[4 * MAXN];\nvoid build(int id,int l,int r){}\nint main(){ build(1, 1, n); }";
    expect(semanticHints(code, det("segment_tree"))).toEqual({ segment_tree: "tree", segment_base: 1 });
  });
  it("DSU và Fenwick", () => {
    const code = "int p[100], bit[100];\nint find(int x) { return p[x] == x ? x : p[x] = find(p[x]); }\nvoid upd(int i,int v){ for(; i<=n; i += i & -i) bit[i] += v; }";
    expect(semanticHints(code, det("dsu", "fenwick"))).toEqual({ dsu: "p", fenwick: "bit" });
  });
  it("không có kỹ thuật thì không gợi ý", () => {
    expect(semanticHints("int tree[4*N];", { techniques: [] })).toEqual({});
  });
});

describe("lỗi biên dịch g++", () => {
  const text = "main.cpp: In function ‘int main()’:\nmain.cpp:3:10: error: expected primary-expression before ‘;’ token\n    3 |  int x = ;\n      |          ^\nmain.cpp:5:1: warning: unused\nmain.cpp:3:10: error: expected primary-expression before ‘;’ token\n";
  it("đọc dòng/cột, bỏ trùng", () => {
    expect(parseGccErrors(text)).toEqual([
      { line: 3, col: 10, severity: "error", message: "expected primary-expression before ‘;’ token" },
      { line: 5, col: 1, severity: "warning", message: "unused" },
    ]);
  });
  it("tín hiệu", () => {
    expect(signalOf("Lỗi khi chạy: SIGFPE, lỗi số học")).toBe("SIGFPE");
    expect(signalOf("khác")).toBeNull();
  });
});

describe("indexNames", async () => {
  const { indexNames } = await import("../lib/trace");
  it("chỉ lấy biến đánh chỉ số trực tiếp", () => {
    const m = indexNames("tree[id] = tree[2 * id] + a[l]; dp[i][j - 1]; // b[k]");
    expect([...m.get("tree")!]).toEqual(["id"]);
    expect([...m.get("a")!]).toEqual(["l"]);
    expect([...m.get("dp")!]).toEqual(["i", "j"]);
    expect(m.has("b")).toBe(false);
  });
});

test("fmt hiện struct và mảng lồng dễ đọc, không phải JSON thô", () => {
  expect(fmt({ u: 2, v: 3, w: "1" })).toBe("{u: 2, v: 3, w: 1}");
  expect(fmt([1, [2, 3], null, true])).toBe("[1, [2, 3], null, true]");
  expect(fmt([{ x: 1 }])).toBe("[{x: 1}]");
});

describe("prevValue khi stack sâu bị cắt còn cửa sổ frame trong cùng", () => {
  const fr = (n: number) => ({ func: "f", line: 3, locals: { n: { type: "int", value: n, kind: "scalar" } } });
  const deep = (i: number, depth: number, ns: number[]): Step => ({ step: i, line: 3, func: "f", depth, stack: ns.map(fr), globals: {}, changed: [], stack_truncated: true }) as Step;
  it("so frame theo độ sâu tuyệt đối, không theo chỉ số trong stack", () => {
    const steps = [deep(0, 50, [10, 11, 12]), deep(1, 51, [11, 12, 13])];
    expect(prevValue(steps, 1, { scope: "l", frame: 0, name: "n" })).toBe(11);
    expect(prevValue(steps, 1, { scope: "l", frame: 1, name: "n" })).toBe(12);
    expect(prevValue(steps, 1, { scope: "l", frame: 2, name: "n" })).toBeUndefined();
  });
});

describe("abortReason", () => {
  const base = "Lỗi khi chạy: SIGABRT, chương trình tự dừng (assert sai, ngoại lệ không được bắt, hoặc lỗi cấp phát), tại dòng 6";
  it("đọc ngoại lệ và assert mà engine nối vào câu lỗi", () => {
    expect(abortReason(base + ". Lý do: ngoại lệ std::out_of_range: vector::_M_range_check: __n (which is 3)")).toEqual({
      kind: "exception", type: "std::out_of_range", what: "vector::_M_range_check: __n (which is 3)",
    });
    expect(abortReason(base + ". Lý do: ngoại lệ int")).toEqual({ kind: "exception", type: "int", what: "" });
    expect(abortReason(base + ". Lý do: assert sai: n % 2 == 0")).toEqual({ kind: "assert", expr: "n % 2 == 0" });
    expect(abortReason(base)).toBeNull();
  });
  it("khớp đúng định dạng engine đang sinh", () => {
    const src = readFileSync(join(__dirname, "../../../engine/cpviz_engine/trace_cpp.py"), "utf8");
    for (const marker of ['f"{err}. Lý do: {reason}"', 'f"ngoại lệ {m.group(1)}"', 'f"assert sai: {m.group(1)}"', 'f": {m.group(2).strip()}"'])
      expect(src).toContain(marker);
  });
});
