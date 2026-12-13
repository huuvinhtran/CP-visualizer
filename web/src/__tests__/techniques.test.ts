import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { TECH_GROUPS_EN, TECH_NAMES_EN, techGroup, techName } from "../i18n/techniques";

const engine = readFileSync(join(__dirname, "../../../engine/cpviz_engine/detect_techniques.py"), "utf8");
const rules = [...engine.matchAll(/^\s{4}\("(\w+)", "[^"]*", "([^"]+)", "L\d"/gm)];

describe("tên kỹ thuật tiếng Anh", () => {
  it("mọi luật của engine đều có tên và nhóm tiếng Anh", () => {
    expect(rules.length).toBeGreaterThan(80);
    expect(rules.map((m) => m[1]).filter((id) => !TECH_NAMES_EN[id])).toEqual([]);
    expect([...new Set(rules.map((m) => m[2]))].filter((g) => !TECH_GROUPS_EN[g])).toEqual([]);
  });
  it("tiếng Việt giữ tên của engine, id lạ thì dùng tên của engine", () => {
    expect(techName("vi", { id: "dsu", name: "DSU (Hợp nhất tập)" })).toBe("DSU (Hợp nhất tập)");
    expect(techName("en", { id: "priority_queue", name: "Hàng đợi ưu tiên (heap)" })).toBe("Priority queue (heap)");
    expect(techName("en", { id: "new_rule", name: "Luật mới" })).toBe("Luật mới");
    expect(techGroup("en", "D. Đồ thị")).toBe("D. Graphs");
  });
});
