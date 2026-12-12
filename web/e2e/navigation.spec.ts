// Điều hướng trace: phím tắt, ô số bước, bấm dòng, F10/Shift+F11, nhảy theo biến, tự chạy, chế độ đoán.
import { expect, test } from "@playwright/test";
import { curLine, runCode, stepInput, watchErrors } from "./helpers";

const REC = `#include <bits/stdc++.h>
using namespace std;

int f(int n) {
    if (n == 0) return 0;
    int r = f(n - 1);
    return r + n;
}

int main() {
    int total = 0;
    for (int i = 0; i < 3; i++) {
        total += i;
    }
    int x = f(3);
    cout << total + x << "\\n";
}
`;

test.describe("điều hướng", () => {
  test.beforeEach(async ({ page }) => {
    await runCode(page, REC);
    await expect(page.locator(".viewer")).toBeVisible();
  });

  test("phím mũi tên, Home/End, PageUp/PageDown, ô số bước", async ({ page }) => {
    const errors = watchErrors(page);
    const total = Number((await page.locator(".stepbox").innerText()).match(/\/\s*(\d+)/)![1]);
    expect(total).toBeGreaterThan(10);
    await expect(stepInput(page)).toHaveValue("1");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(stepInput(page)).toHaveValue("3");
    await page.keyboard.press("ArrowLeft");
    await expect(stepInput(page)).toHaveValue("2");
    await page.keyboard.press("End");
    await expect(stepInput(page)).toHaveValue(String(total));
    await page.keyboard.press("ArrowRight"); // không vượt quá cuối
    await expect(stepInput(page)).toHaveValue(String(total));
    await page.keyboard.press("Home");
    await expect(stepInput(page)).toHaveValue("1");
    await page.keyboard.press("PageDown");
    await expect(stepInput(page)).toHaveValue("11");
    await page.keyboard.press("PageUp");
    await expect(stepInput(page)).toHaveValue("1");
    // gõ số bước
    await stepInput(page).fill("5");
    await stepInput(page).press("Enter");
    await expect(stepInput(page)).toHaveValue("5");
    await stepInput(page).fill("99999");
    await stepInput(page).press("Enter");
    await expect(stepInput(page)).toHaveValue(String(total));
    // gõ trong ô số bước không làm phím tắt chạy
    await stepInput(page).fill("");
    await stepInput(page).press("ArrowLeft");
    await stepInput(page).press("Escape");
    await expect(stepInput(page)).toHaveValue(String(total));
    expect(errors).toEqual([]);
  });

  test("nút trên thanh điều khiển", async ({ page }) => {
    await page.getByRole("button", { name: "Tiến một bước (→)" }).click();
    await expect(stepInput(page)).toHaveValue("2");
    await page.getByRole("button", { name: "Tiến 10 bước (PageDown)" }).click();
    await expect(stepInput(page)).toHaveValue("12");
    await page.getByRole("button", { name: "Về bước đầu (Home)" }).click();
    await expect(stepInput(page)).toHaveValue("1");
    // Space khi đang focus nút không được bấm nút đó lần nữa
    await page.getByRole("button", { name: "Tiến một bước (→)" }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(stepInput(page)).toHaveValue("2");
  });

  test("bấm dòng chạy tới lần thực thi kế tiếp", async ({ page }) => {
    await page.locator('.code .ln[data-line="13"]').click();
    await expect(curLine(page)).toHaveText("13");
    const s1 = Number(await stepInput(page).inputValue());
    await page.locator('.code .ln[data-line="13"]').click();
    await expect(curLine(page)).toHaveText("13");
    expect(Number(await stepInput(page).inputValue())).toBeGreaterThan(s1);
  });

  test("F10 bước qua, Shift+F11 ra khỏi hàm", async ({ page }) => {
    await page.locator('.code .ln[data-line="15"]').click(); // int x = f(3);
    await expect(curLine(page)).toHaveText("15");
    await page.keyboard.press("F10");
    await expect(curLine(page)).toHaveText("16"); // không đi vào f
    await page.keyboard.press("Home");
    await page.locator('.code .ln[data-line="6"]').click(); // trong f
    await expect(page.locator(".frame")).not.toHaveCount(1);
    const depth = await page.locator(".frame").count();
    await page.keyboard.press("Shift+F11");
    await expect(page.locator(".frame")).toHaveCount(depth - 1);
  });

  test("nhảy tới lần đổi kế tiếp / trước đó của biến", async ({ page }) => {
    // total chưa có ở bước 1 (dòng khai báo chưa chạy), = 0 ở bước 2 → 1 (bước 6) → 3 (bước 8)
    await page.keyboard.press("ArrowRight");
    const row = page.locator("table.vars tr", { has: page.locator("td.k", { hasText: /^total/ }) }).first();
    const next = row.getByRole("button", { name: "Lần đổi kế tiếp của total" });
    const prev = row.getByRole("button", { name: "Lần đổi trước của total" });
    await expect(prev).toBeDisabled();
    await row.hover();
    await next.click();
    await expect(stepInput(page)).toHaveValue("6");
    await expect(row).toHaveClass(/chg/);
    await row.hover();
    await next.click();
    await expect(stepInput(page)).toHaveValue("8");
    await expect(next).toBeDisabled();
    await row.hover();
    await prev.click();
    await expect(stepInput(page)).toHaveValue("6");
  });

  test("tự chạy, dừng, chạy lại từ đầu khi đang ở cuối", async ({ page }) => {
    await page.locator(".speed input").fill("4");
    await page.keyboard.press("End");
    await page.locator(".controls .play").click(); // ở cuối: quay về đầu rồi chạy
    await expect(page.locator(".controls .play")).toHaveText("⏸ Dừng");
    await expect.poll(async () => Number(await stepInput(page).inputValue())).toBeGreaterThan(3);
    await page.keyboard.press("Space");
    await expect(page.locator(".controls .play")).toHaveText("▶ Chạy");
    const s = await stepInput(page).inputValue();
    await page.waitForTimeout(400);
    await expect(stepInput(page)).toHaveValue(s);
    // tự dừng ở cuối
    await page.keyboard.press("Space");
    await expect(page.locator(".controls .play")).toHaveText("▶ Chạy", { timeout: 20_000 });
    const total = (await page.locator(".stepbox").innerText()).match(/\/\s*(\d+)/)![1];
    await expect(stepInput(page)).toHaveValue(total);
  });

  test("chế độ đoán dòng tiếp theo", async ({ page }) => {
    await page.getByLabel("Đoán dòng tiếp theo").check();
    await expect(page.getByText("Chế độ đoán: bấm vào dòng")).toBeVisible();
    await page.keyboard.press("ArrowRight"); // không đi được: phải đoán
    await expect(stepInput(page)).toHaveValue("1");
    await page.locator('.code .ln[data-line="11"]').click();
    await expect(stepInput(page)).toHaveValue("2");
    await expect(page.getByText(/đoán đúng \d\/1/)).toBeVisible();
    await page.locator('.code .ln[data-line="3"]').click(); // chắc chắn sai
    await expect(page.getByText(/đoán đúng \d\/2/)).toBeVisible();
    await page.getByLabel("Đoán dòng tiếp theo").uncheck();
    await page.keyboard.press("ArrowRight");
    await expect(stepInput(page)).toHaveValue("4");
  });

  test("vạch lời gọi hàm trên thanh tua và thanh trượt", async ({ page }) => {
    await expect(page.locator(".marks .mark")).toHaveCount(4); // f(3), f(2), f(1), f(0)
    const slider = page.getByLabel("Thanh tua các bước");
    await slider.fill("0");
    await expect(stepInput(page)).toHaveValue("1");
  });
});
