// F13: mọi chuỗi giao diện ở file ngôn ngữ. Kiểm tra các file cùng bộ khoá, cùng biến {x},
// và mọi khoá t("...") trong code đều có.
import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import vi from "../i18n/messages/vi.json";
import en from "../i18n/messages/en.json";
import { EXAMPLES } from "../examples";

const SRC = join(__dirname, "..");
const vars = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    if (statSync(p).isDirectory()) return f === "__tests__" ? [] : files(p);
    return /\.tsx?$/.test(f) ? [p] : [];
  });
}

describe("file ngôn ngữ", () => {
  it("vi và en cùng bộ khoá và cùng biến", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(vi).sort());
    for (const k of Object.keys(vi) as (keyof typeof vi)[]) expect(vars(en[k]), k).toEqual(vars(vi[k]));
  });
  it("mọi khoá dùng trong code đều có", () => {
    const used = new Set<string>();
    for (const f of files(SRC)) for (const m of readFileSync(f, "utf8").matchAll(/\bt\("([\w.]+)"/g)) used.add(m[1]);
    for (const ex of EXAMPLES) used.add(`example.${ex.id}`);
    for (const k of ["tab.code", "tab.viz", "tab.io", "editor.collapse", "editor.expand", "legal.terms.title", "legal.privacy.title",
      "result.jail_timeout", "result.jail_cpu_limit", "result.jail_output_limit", "result.jail_runtime_error"]) used.add(k);
    const missing = [...used].filter((k) => !(k in vi));
    expect(missing).toEqual([]);
  });
  it("có ít nhất 8 ví dụ", () => {
    expect(EXAMPLES.length).toBeGreaterThanOrEqual(8);
    for (const ex of EXAMPLES) expect(ex.code).toContain("main");
  });
});
