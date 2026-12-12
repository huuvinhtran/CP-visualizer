import { expect, type Page } from "@playwright/test";

/** Ghi lỗi JavaScript và lỗi console (trừ lỗi mạng mà test cố ý gây ra). */
export function watchErrors(page: Page, allow: RegExp[] = []) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    const txt = m.text();
    if (allow.some((r) => r.test(txt))) return;
    errors.push(txt);
  });
  page.on("dialog", (d) => {
    errors.push("dialog: " + d.message());
    d.dismiss();
  });
  return errors;
}

/** Mở trang chính với code + input cho sẵn (qua bản nháp trong localStorage). */
export async function openWith(page: Page, code: string, stdin = "") {
  await page.goto("/vi/");
  await page.evaluate(([c, s]) => localStorage.setItem("cpviz.draft.v1", JSON.stringify({ code: c, stdin: s })), [code, stdin]);
  await page.reload();
  // máy tính: chờ Monaco gắn xong (trước đó là textarea tạm); điện thoại: textarea
  const mobile = await page.evaluate(() => matchMedia("(pointer: coarse)").matches);
  await expect(page.locator(mobile ? ".plain-editor" : ".monaco-editor").first()).toBeVisible();
}

export async function run(page: Page) {
  await page.locator("header button.primary").click();
  await expect(page.locator(".outcome, .banner.err").first()).toBeVisible({ timeout: 60_000 });
}

export async function runCode(page: Page, code: string, stdin = "") {
  await openWith(page, code, stdin);
  await run(page);
}

export const stepInput = (page: Page) => page.getByLabel("Số bước, gõ rồi Enter để nhảy tới");
export const curLine = (page: Page) => page.locator(".code .ln.cur .no");
export const stdoutPane = (page: Page) => page.locator(".io pre").nth(1);
