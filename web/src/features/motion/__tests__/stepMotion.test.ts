import { describe, expect, it } from "vitest";
import { stepMotion } from "../useStepMotion";
import { bezier } from "../flip";

describe("stepMotion", () => {
  it("chỉ khi đi đúng một bước, từng bước hoặc đang tự chạy", () => {
    expect(stepMotion(5, 4, true, false, 2, false).on).toBe(true);
    expect(stepMotion(4, 5, true, false, 2, false).on).toBe(true);
    expect(stepMotion(5, 4, false, true, 2, false).on).toBe(true);
    expect(stepMotion(5, 4, false, false, 2, false).on).toBe(false);
    expect(stepMotion(14, 4, true, false, 2, false).on).toBe(false);
    expect(stepMotion(4, 4, true, false, 2, false).on).toBe(false);
  });
  it("reduced motion: không bao giờ", () => {
    expect(stepMotion(5, 4, true, false, 2, false).on).toBe(true);
    expect(stepMotion(5, 4, true, false, 2, true).on).toBe(false);
  });
  it("tối đa 420 ms, khi tự chạy không quá 60% nhịp bước", () => {
    expect(stepMotion(5, 4, true, false, 4, false).ms).toBe(420);
    expect(stepMotion(5, 4, false, true, 0, false).ms).toBe(420);
    expect(stepMotion(5, 4, false, true, 2, false).ms).toBe(240);
    expect(stepMotion(5, 4, false, true, 4, false).ms).toBe(48);
  });
  it("giữ phím mũi tên (bước cách nhau dưới 90 ms) là tua: không hoạt ảnh", () => {
    expect(stepMotion(5, 4, true, false, 2, false, 33).on).toBe(false);
    expect(stepMotion(5, 4, true, false, 2, false, 400).on).toBe(true);
    expect(stepMotion(5, 4, false, true, 4, false, 80).on).toBe(true);
  });
});

describe("bezier", () => {
  it("đi từ 0 tới 1, tăng dần, chạy nhanh lúc đầu", () => {
    const e = bezier("cubic-bezier(0.22, 1, 0.36, 1)");
    expect(e(0)).toBe(0);
    expect(e(1)).toBe(1);
    let last = 0;
    for (let t = 0.05; t < 1; t += 0.05) {
      expect(e(t)).toBeGreaterThanOrEqual(last);
      last = e(t);
    }
    expect(e(0.5)).toBeGreaterThan(0.85);
  });
});
