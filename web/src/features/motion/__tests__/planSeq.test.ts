import { describe, expect, it } from "vitest";
import { changedCells, isElementCopy, planSeq } from "../planSeq";

const moves = (m: Map<number, number>) => [...m].sort((a, b) => a[0] - b[0]);

describe("planSeq", () => {
  it("đổi chỗ hai ô: mỗi giá trị trượt sang ô kia", () => {
    const p = planSeq([5, 1, 4], [1, 5, 4]);
    expect(moves(p.moves)).toEqual([[0, 1], [1, 0]]);
    expect(p.written).toEqual([]);
    expect(changedCells(p, "vector")).toEqual(new Set([0, 1]));
  });

  it("hàng đợi lấy ra ở đầu: các phần tử còn lại trượt lên, không ô nào bị tô", () => {
    const p = planSeq([[0, 0], [1, 0], [0, 1]], [[1, 0], [0, 1]]);
    expect(moves(p.moves)).toEqual([[0, 1], [1, 2]]);
    expect(p.removed).toEqual([0]);
    expect(changedCells(p, "queue")).toEqual(new Set());
  });

  it("phần tử bị lấy ra: đỉnh stack, ô bị ghi đè; đổi chỗ thì không ai bị lấy ra", () => {
    const pop = planSeq([1, 2, 3], [1, 2]);
    expect(pop.removed).toEqual([2]);
    expect(pop.moves.size).toBe(0);
    expect(planSeq([1, 2, 3], [1, 9, 3]).removed).toEqual([1]);
    expect(planSeq([5, 1, 4], [1, 5, 4]).removed).toEqual([]);
    expect(planSeq([3, 4], [2, 3, 4]).removed).toEqual([]);
  });

  it("thêm vào cuối: chỉ ô mới", () => {
    const p = planSeq([[1, 0]], [[1, 0], [0, 1]]);
    expect(p.added).toEqual([1]);
    expect(p.moves.size).toBe(0);
    expect(changedCells(p, "queue")).toEqual(new Set([1]));
  });

  it("deque thêm ở đầu: phần tử cũ trượt sang phải", () => {
    const p = planSeq([3, 4], [2, 3, 4]);
    expect(moves(p.moves)).toEqual([[1, 0], [2, 1]]);
    expect(p.written).toEqual([0]);
    expect(changedCells(p, "deque")).toEqual(new Set([0]));
  });

  it("heap của priority_queue: phần tử bị đẩy xuống trượt theo, phần tử mới được tô", () => {
    const p = planSeq([[1, 0], [3, 2], [5, 1]], [[1, 0], [2, 3], [5, 1], [3, 2]]);
    expect(moves(p.moves)).toEqual([[3, 1]]);
    expect(p.written).toEqual([1]);
    expect(changedCells(p, "priority_queue")).toEqual(new Set([1]));
  });

  it("ngăn xếp: đẩy lên đỉnh là ô mới ở cuối", () => {
    expect(planSeq([1, 2], [1, 2, 7]).added).toEqual([2]);
    expect(planSeq([1, 2, 7], [1, 2]).moves.size).toBe(0);
  });

  it("ghi một ô bằng giá trị mới: ghi tại chỗ", () => {
    const p = planSeq([0, 0, 0], [0, 9, 0]);
    expect(p.written).toEqual([1]);
    expect(p.moves.size).toBe(0);
  });

  it("chép từ ô nguồn duy nhất chỉ khi dòng vừa chạy là lệnh chép", () => {
    const p = planSeq([1, 3, 5, 2], [1, 3, 5, 5], true);
    expect(moves(p.moves)).toEqual([[3, 2]]);
    expect(p.copied).toBe(true);
    expect(planSeq([1, 3, 5, 2], [1, 3, 5, 5]).written).toEqual([3]);
  });

  it("giá trị trùng thì không đoán đường đi", () => {
    expect(planSeq([1, 1, 2, 2], [2, 2, 1, 1]).moves.size).toBe(0);
    expect(moves(planSeq([1, 1, 2], [2, 1, 1]).moves)).toEqual([[0, 2], [2, 0]]);
    expect(planSeq([7, 7, 3], [7, 7, 7], true).written).toEqual([2]);
  });

  it("không có giá trị trước: không có kế hoạch", () => {
    const p = planSeq(undefined, [1, 2]);
    expect(p.moves.size + p.added.length + p.written.length).toBe(0);
  });
});

describe("isElementCopy", () => {
  it("nhận lệnh chép nguyên ô của cùng mảng", () => {
    expect(isElementCopy("        a[j + 1] = a[j];", "a")).toBe(true);
    expect(isElementCopy("dp[i] = dp[i - 1];", "dp")).toBe(true);
  });
  it("không nhận phép tính hay mảng khác", () => {
    expect(isElementCopy("a[j + 1] = a[j] + 1;", "a")).toBe(false);
    expect(isElementCopy("a[i] = b[i];", "a")).toBe(false);
    expect(isElementCopy("if (a[i] == a[j]) x++;", "a")).toBe(false);
    expect(isElementCopy("a[i] = a[j];", "a.b")).toBe(false);
  });
});
