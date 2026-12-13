// Điện thoại (Pixel 7): editor là textarea, kết quả xem theo 3 tab, không tràn ngang.
import { expect, test } from "@playwright/test";
import { stepInput, watchErrors } from "./helpers";

test("chạy ví dụ và xem trên điện thoại", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/vi/");
  await expect(page.locator(".plain-editor")).toBeVisible();
  await expect(page.locator(".monaco-editor")).toHaveCount(0);
  await page.locator("header select").first().selectOption("segment_tree");
  await expect(page.locator(".plain-editor")).toHaveValue(/long long tree\[4 \* MAXN\]/);
  await page.locator("header button.primary").click();
  await expect(page.locator(".viewer.narrow")).toBeVisible({ timeout: 60_000 });
  // nút điều khiển chạm được
  await page.getByRole("button", { name: "Tiến một bước (→)" }).tap();
  await expect(stepInput(page)).toHaveValue("2");
  await page.getByRole("tab", { name: "Hình" }).tap();
  await expect(page.locator(".panel h2", { hasText: "Call stack" })).toBeVisible();
  await page.getByRole("button", { name: "Tiến 10 bước (PageDown)" }).tap();
  await expect(page.locator("svg.tree")).toBeVisible();
  await page.getByRole("tab", { name: "Vào/ra" }).tap();
  await expect(page.locator(".io")).toBeVisible();
  await page.getByRole("tab", { name: "Code" }).tap();
  await expect(page.locator(".code .ln.cur")).toBeVisible();
  // không tràn ngang
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  // bước qua hàm được gọi cũng có trên điện thoại (nút chỉ có biểu tượng)
  const at = Number(await stepInput(page).inputValue());
  await page.getByRole("button", { name: "Bước qua" }).tap();
  await expect.poll(async () => Number(await stepInput(page).inputValue())).toBeGreaterThan(at);
  // gõ code trong textarea rồi chạy
  await page.locator(".plain-editor").fill("#include <cstdio>\nint main() {\n    int x = 7;\n    printf(\"%d\\n\", x * 6);\n}\n");
  await expect(page.getByText("Code đã thay đổi")).toBeVisible();
  await page.locator("header button.primary").tap();
  await expect(page.getByText("Code đã thay đổi")).toHaveCount(0, { timeout: 60_000 });
  await page.getByRole("tab", { name: "Vào/ra" }).tap();
  await page.getByRole("button", { name: "Tới bước cuối (End)" }).tap();
  await expect(page.locator(".io pre").nth(1)).toHaveText("42\n", { useInnerText: true });
  expect(errors).toEqual([]);
});

test("sau khi chạy, màn hình cuộn tới kết quả và đi bước không kéo trang", async ({ page }) => {
  await page.goto("/vi/");
  await page.locator("header select").first().selectOption("bubble_sort");
  await page.locator("header button.primary").click();
  await expect(page.locator(".viewer.narrow")).toBeVisible({ timeout: 60_000 });
  // phần kết quả ở nửa trên màn hình (hoặc trang đã cuộn hết cỡ)
  await expect
    .poll(() => page.evaluate(() => {
      const top = document.querySelector(".techs, .banners")!.getBoundingClientRect().top;
      const atEnd = scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
      return top >= 0 && (top < innerHeight / 2 || atEnd);
    }))
    .toBe(true);
  const y = await page.evaluate(() => scrollY);
  for (let i = 0; i < 15; i++) await page.getByRole("button", { name: "Tiến một bước (→)" }).tap();
  expect(Math.abs((await page.evaluate(() => scrollY)) - y)).toBeLessThan(5);
  await expect(page.locator(".code .ln.cur")).toBeInViewport();
});
