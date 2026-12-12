// Link chia sẻ: tạo, mã xoá một lần, ?step=N không tin cậy, sửa và chạy lại, xoá, link không tồn tại.
import { expect, test } from "@playwright/test";
import { runCode, stepInput, watchErrors } from "./helpers";

const CODE = "#include <bits/stdc++.h>\nusing namespace std;\nint main() {\n    int a, b;\n    cin >> a >> b;\n    int s = a + b;\n    cout << s << \"\\n\";\n}\n";

test("tạo link, mở, ?step, sửa và chạy lại, xoá", async ({ page, browser }) => {
  const errors = watchErrors(page, [/status of 410/]);
  await runCode(page, CODE + "// " + Date.now(), "3 4");
  await page.getByRole("button", { name: "Chia sẻ" }).click();
  const dialog = page.locator("dialog[open]");
  await expect(dialog).toContainText("Đã tạo link chia sẻ");
  const url = await dialog.getByLabel("Link chia sẻ").inputValue();
  const token = await dialog.locator("input.mono").inputValue();
  expect(url).toMatch(/\/vi\/s\/[A-Za-z0-9_-]{10}$/);
  expect(token.length).toBeGreaterThan(20);
  await dialog.getByRole("button", { name: "Xong" }).click();
  await expect(dialog).toHaveCount(0);

  // người khác mở link (trình duyệt khác, không có mã xoá)
  const other = await browser.newContext();
  const p2 = await other.newPage();
  const e2 = watchErrors(p2, [/status of 403/]);
  await p2.goto(url + "?step=3");
  await expect(p2.locator(".viewer")).toBeVisible();
  await expect(p2.getByText("Bản chụp chỉ đọc")).toBeVisible();
  await expect(stepInput(p2)).toHaveValue("3");
  // URL theo bước đang xem
  await p2.keyboard.press("ArrowRight");
  await expect(p2).toHaveURL(/\?step=4$/);
  // ?step lạ
  for (const [q, want] of [["?step=999999", "last"], ["?step=abc", "1"], ["?step=-2", "1"], ["?step=0", "1"], ["?step=1e3", "1"]] as const) {
    await p2.goto(url + q);
    await expect(p2.locator(".viewer")).toBeVisible();
    const total = (await p2.locator(".stepbox").innerText()).match(/\/\s*(\d+)/)![1];
    await expect(stepInput(p2)).toHaveValue(want === "last" ? total : want);
  }
  // người khác không có mã: ô mã trống
  await p2.getByRole("button", { name: "Xoá link này…" }).click();
  await expect(p2.locator(".delete-box input")).toHaveValue("");
  await p2.locator(".delete-box input").fill("sai-ma-xoa");
  await p2.locator(".delete-box button.danger").click();
  await expect(p2.locator(".delete-box .banner.err")).toContainText("Mã xoá không đúng");
  // sửa và chạy lại → editor có code + input của link
  await p2.getByRole("button", { name: "Sửa và chạy lại" }).click();
  await expect(p2).toHaveURL(/\/vi\/$/);
  await expect(p2.locator("textarea.stdin")).toHaveValue("3 4");
  await expect(p2.locator(".monaco-editor")).toContainText("int s = a + b;");
  expect(e2).toEqual([]);
  await other.close();

  // người tạo: mã đã được nhớ sẵn, xoá
  await page.goto(url);
  await page.getByRole("button", { name: "Xoá link này…" }).click();
  await expect(page.locator(".delete-box input")).toHaveValue(token);
  await page.locator(".delete-box button.danger").click();
  await expect(page.getByText("Đã xoá link.")).toBeVisible();
  await page.goto(url);
  await expect(page.locator(".banner.err")).toContainText("đã bị người tạo xoá");
  expect(errors).toEqual([]);
});

test("link không tồn tại và đường dẫn lạ", async ({ page }) => {
  await page.goto("/vi/s/khongtontai1");
  await expect(page.locator(".banner.err")).toContainText("không tồn tại");
  await page.goto("/vi/s/<script>");
  await expect(page).toHaveURL(/\/vi\/$/);
  await page.goto("/fr/abc");
  await expect(page).toHaveURL(/\/vi\/$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/vi\/$/);
});

test("chia sẻ lượt lỗi dịch vẫn mở được (không có trace)", async ({ page }) => {
  await runCode(page, "int main() { return x; }\n// " + Date.now());
  await expect(page.locator(".banner.err")).toContainText("Lỗi dịch");
  await page.getByRole("button", { name: "Chia sẻ" }).click();
  const url = await page.locator("dialog[open]").getByLabel("Link chia sẻ").inputValue();
  await page.goto(url);
  await expect(page.locator(".banner.err")).toContainText("Lỗi dịch");
  await expect(page.locator("pre.codeblock")).toContainText("return x;");
});

test("nút Chia sẻ tắt khi code đã sửa sau lần chạy", async ({ page }) => {
  await runCode(page, CODE, "1 2");
  await expect(page.getByRole("button", { name: "Chia sẻ" })).toBeEnabled();
  await page.locator("textarea.stdin").fill("5 6");
  await expect(page.getByText("Code đã thay đổi so với lần chạy đang xem")).toBeVisible();
  await expect(page.getByRole("button", { name: "Chia sẻ" })).toBeDisabled();
});
