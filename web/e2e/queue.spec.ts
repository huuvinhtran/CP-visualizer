// Hàng đợi: khi worker bận, hiện vị trí trong hàng; Huỷ chờ quay về trạng thái ban đầu.
import { expect, test } from "@playwright/test";
import { openWith, watchErrors } from "./helpers";

const SLOW = (tag: string) => `#include <bits/stdc++.h>\nint main() {\n    for (volatile long long i = 0; ; i++) {}\n}\n// ${tag}\n`;

test("hiện vị trí trong hàng đợi, rồi xong; huỷ chờ", async ({ page, request }) => {
  test.setTimeout(120_000);
  const errors = watchErrors(page);
  const tag = String(Date.now());
  // chiếm cả 2 slot worker + 1 lượt xếp hàng (mỗi lượt ~10 s)
  for (let i = 0; i < 3; i++) await request.post("/api/v1/runs", { data: { code: SLOW(`${tag}-${i}`), stdin: "" } });
  await openWith(page, `#include <cstdio>\nint main() {\n    printf("q\\n");\n}\n// ${tag}`);
  await page.locator("header button.primary").click();
  await expect(page.locator(".status")).toContainText(/Đang xếp hàng: còn \d+ lượt phía trước/);
  await expect(page.locator(".viewer")).toBeVisible({ timeout: 60_000 });

  // huỷ chờ
  for (let i = 3; i < 6; i++) await request.post("/api/v1/runs", { data: { code: SLOW(`${tag}-${i}`), stdin: "" } });
  await openWith(page, `int main() { return 0; }\n// huy-${tag}`);
  await page.locator("header button.primary").click();
  await page.getByRole("button", { name: "Huỷ chờ" }).click();
  await expect(page.getByRole("heading", { name: "Xem code của bạn chạy từng bước" })).toBeVisible();
  await expect(page.locator("header button.primary")).toBeEnabled();
  expect(errors).toEqual([]);
});
