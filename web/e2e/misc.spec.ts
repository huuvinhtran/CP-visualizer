// Tiếng Anh, trang điều khoản, bản nháp, Ctrl+Enter, thu gọn editor, đổi ví dụ khi đang chạy, hiệu năng.
import { expect, test } from "@playwright/test";
import { openWith, run, stepInput, watchErrors } from "./helpers";

test("đổi sang tiếng Anh và quay lại", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/vi/");
  await page.getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/\/en\/$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { name: "Watch your code run step by step" })).toBeVisible();
  await page.locator("header select").first().selectOption("sum");
  await page.locator("header button.primary").click();
  await expect(page.locator(".viewer")).toBeVisible();
  await expect(page.getByText("Call stack")).toBeVisible();
  await page.getByRole("link", { name: "Privacy" }).click();
  await expect(page.getByRole("heading", { name: "Privacy" })).toBeVisible();
  await page.getByRole("link", { name: "Tiếng Việt" }).click();
  await expect(page).toHaveURL(/\/vi\/privacy$/);
  await expect(page.getByRole("heading", { name: "Quyền riêng tư" })).toBeVisible();
  await page.getByRole("link", { name: "Điều khoản" }).click();
  await expect(page.getByRole("heading", { name: "Điều khoản sử dụng" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Quyền riêng tư" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("bản nháp được giữ khi tải lại trang", async ({ page }) => {
  await openWith(page, "int main() { return 0; }\n// nhap-" + Date.now(), "1 2 3");
  await page.locator("textarea.stdin").fill("9 9 9");
  await page.waitForTimeout(600);
  await page.reload();
  await expect(page.locator("textarea.stdin")).toHaveValue("9 9 9");
});

test("bản nháp: mở trang không đè nháp tab khác vừa ghi; sửa rồi tải lại ngay vẫn giữ", async ({ page }) => {
  await openWith(page, "int main() { return 0; }\n// nhap2-" + Date.now(), "1");
  await page.evaluate(() => localStorage.setItem("cpviz.draft.v1", JSON.stringify({ code: "TAB_KHAC", stdin: "" })));
  await page.waitForTimeout(600);
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("cpviz.draft.v1")!).code)).toBe("TAB_KHAC");

  await openWith(page, "int main() { return 0; }\n// nhap3-" + Date.now(), "1");
  await page.locator("textarea.stdin").fill("7 7");
  await page.reload();
  await expect(page.locator("textarea.stdin")).toHaveValue("7 7");
});

test("Ctrl+Enter trong editor chạy code; thu gọn editor", async ({ page }) => {
  await openWith(page, "#include <cstdio>\nint main() {\n    printf(\"hi\\n\");\n}\n");
  await page.locator(".monaco-editor .view-lines").click();
  await page.keyboard.press("Control+Enter");
  await expect(page.locator(".viewer")).toBeVisible({ timeout: 60_000 });
  // phím mũi tên trong editor không đi bước
  await page.locator(".monaco-editor .view-lines").click();
  await page.keyboard.press("ArrowRight");
  await expect(stepInput(page)).toHaveValue("1");
  await page.locator(".editor-panel h2 button").click();
  await expect(page.locator("main.split.wide")).toBeVisible();
  await expect(page.locator(".editor-panel")).toBeHidden();
  await page.getByRole("button", { name: "Mở lại editor" }).click();
  await expect(page.locator("main.split.wide")).toHaveCount(0);
  await expect(page.locator(".monaco-editor")).toBeVisible();
});

test("đổi ví dụ khi đang chờ kết quả thì bỏ lượt cũ", async ({ page }) => {
  const home = page.getByRole("heading", { name: "Xem code của bạn chạy từng bước" });
  // 1. huỷ ngay lúc đang gửi code (POST /runs chậm)
  await openWith(page, "#include <cstdio>\nint main() {\n    printf(\"a\\n\");\n}\n// " + Date.now());
  await page.route("**/api/v1/runs", async (r) => {
    await new Promise((ok) => setTimeout(ok, 1500));
    await r.continue();
  });
  await page.locator("header button.primary").click();
  await page.locator("header select").first().selectOption("sum");
  await expect(home).toBeVisible();
  await page.waitForTimeout(4000); // lượt cũ xong cũng không được hiện ra
  await expect(home).toBeVisible();
  await expect(page.locator(".outcome, .status")).toHaveCount(0);
  await page.unroute("**/api/v1/runs");
  // 2. huỷ khi đang xếp hàng / đang chạy
  await openWith(page, "#include <bits/stdc++.h>\nint main() {\n    for (volatile long long i = 0; i < 300000000LL; i++) {}\n}\n// " + Date.now());
  await page.locator("header button.primary").click();
  await expect(page.locator(".status")).toBeVisible();
  await page.locator("header select").first().selectOption("sum");
  await expect(home).toBeVisible();
  await page.waitForTimeout(3000);
  await expect(page.locator(".outcome, .status")).toHaveCount(0);
});

test("trace dài 3000 bước: đi bước vẫn nhanh", async ({ page }) => {
  await openWith(page, `#include <bits/stdc++.h>
using namespace std;
int a[64], b[64][16];
int main() {
    vector<int> v;
    map<int, int> m;
    for (int i = 0; i < 100000; i++) {
        a[i % 64] += i;
        b[i % 64][i % 16] = i;
        v.push_back(i % 7);
        if (v.size() > 60) v.erase(v.begin());
        m[i % 50]++;
    }
}
// perf`);
  await run(page);
  await expect(page.locator(".viewer")).toBeVisible();
  await page.keyboard.press("End");
  const t0 = Date.now();
  for (let i = 0; i < 40; i++) await page.keyboard.press("ArrowLeft");
  await expect(stepInput(page)).not.toHaveValue("");
  const per = (Date.now() - t0) / 40;
  console.log(`~${per.toFixed(0)} ms mỗi bước`);
  expect(per).toBeLessThan(150);
});
