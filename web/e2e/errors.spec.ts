// Màn hình lỗi: lỗi dịch, lỗi khi chạy, quá thời gian, quá số bước, tràn bộ nhớ, in quá nhiều,
// mã thoát khác 0, lỗi phía client và lỗi API.
import { expect, test } from "@playwright/test";
import { openWith, run, runCode, stepInput, watchErrors } from "./helpers";

test("lỗi dịch: thông báo + gạch đỏ trong editor", async ({ page }) => {
  const errors = watchErrors(page);
  await runCode(page, "#include <cstdio>\nint main() {\n    int x = ;\n    printf(\"%d\", x);\n}\n");
  await expect(page.locator(".banner.err")).toContainText("Lỗi dịch (CE)");
  await expect(page.locator(".banner.err pre")).toContainText("main.cpp:3");
  await expect(page.locator(".monaco-editor .squiggly-error")).toHaveCount(1);
  await expect(page.locator(".viewer")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Chia sẻ" })).toBeEnabled();
  expect(errors).toEqual([]);
});

test("lỗi khi chạy: SIGSEGV, dòng lỗi, nút tới bước dừng", async ({ page }) => {
  await runCode(page, "#include <bits/stdc++.h>\nint *p = nullptr;\nint main() {\n    int a = 1;\n    a += 2;\n    *p = a;\n    return 0;\n}\n");
  await expect(page.locator(".banner.err")).toContainText("Lỗi khi chạy (RE) ở dòng 6");
  await expect(page.locator(".banner.err")).toContainText("Truy cập bộ nhớ không hợp lệ");
  await page.getByRole("button", { name: "Tới bước chương trình dừng" }).click();
  await expect(page.locator(".code .ln.err")).toHaveAttribute("data-line", "6");
});

test("lỗi khi chạy do ngoại lệ / assert: hiện lý do", async ({ page }) => {
  await runCode(page, "#include <bits/stdc++.h>\nint main() {\n    std::vector<int> v = {1, 2, 3};\n    int s = 0;\n    for (int i = 0; i <= 3; i++) s += v.at(i);\n    return s;\n}\n");
  await expect(page.locator(".banner.err")).toContainText("Lỗi khi chạy (RE) ở dòng 5");
  await expect(page.locator(".banner.err pre")).toContainText("Ngoại lệ không được bắt: std::out_of_range");
  await expect(page.locator(".banner.err pre")).toContainText("(which is 3)");
  await runCode(page, "#include <cassert>\nint main() {\n    int n = 3;\n    assert(n % 2 == 0);\n}\n");
  await expect(page.locator(".banner.err pre")).toHaveText("assert sai: n % 2 == 0");
});

test("quá thời gian: dòng chạy nhiều nhất bấm được", async ({ page }) => {
  test.setTimeout(120_000);
  await runCode(page, "#include <bits/stdc++.h>\nint main() {\n    long long s = 0;\n    for (int i = 0; i < 10; ) {\n        s += i;\n    }\n    printf(\"%lld\", s);\n}\n");
  await expect(page.locator(".banner.err")).toContainText("Quá thời gian (TLE)");
  const hot = page.locator(".hot button").first();
  await expect(hot).toContainText(/dòng [45]/);
  await hot.click();
  await expect(page.locator(".code .ln.cur .no")).toHaveText(/^[45]$/);
  await expect(page.locator(".code .ln.hot")).not.toHaveCount(0);
});

test("quá số bước: báo dừng ghi và vẫn xem được phần đầu", async ({ page }) => {
  await runCode(page, "#include <cstdio>\nint main() {\n    long long s = 0;\n    for (int i = 0; i < 100000; i++) {\n        s += i;\n    }\n    printf(\"%lld\\n\", s);\n}\n");
  await expect(page.locator(".banner.warn")).toContainText("Dừng ghi sau");
  await expect(page.locator(".viewer")).toBeVisible();
  await page.keyboard.press("End");
  await expect(stepInput(page)).toHaveValue(/^\d{4}$/);
});

test("mã thoát khác 0", async ({ page }) => {
  await runCode(page, "int main() {\n    return 3;\n}\n");
  await expect(page.locator(".banner.warn")).toContainText("mã 3");
});

test("tràn bộ nhớ", async ({ page }) => {
  test.setTimeout(120_000);
  await runCode(page, "#include <bits/stdc++.h>\nint main() {\n    std::vector<char> v(1500u << 20);\n    for (size_t i = 0; i < v.size(); i += 4096) v[i] = 1;\n    printf(\"%d\", v[0]);\n}\n");
  await expect(page.locator(".banner.err")).toContainText("Tràn bộ nhớ (MLE) ở dòng 3");
  await expect(page.locator(".viewer")).toBeVisible(); // trace một phần
});

test("in vô hạn: vượt giới hạn output", async ({ page }) => {
  test.setTimeout(120_000);
  await runCode(page, "#include <cstdio>\nint main() {\n    while (true) puts(\"xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\");\n}\n");
  await expect(page.locator(".banner.err").first()).toContainText("Vượt giới hạn output");
  await expect(page.locator(".banners")).toContainText("Output quá dài nên chỉ giữ phần đầu");
});

test("code rỗng và code quá dài bị chặn trước khi gửi", async ({ page }) => {
  let posted = 0;
  page.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/api/v1/runs")) posted++; });
  await openWith(page, "   \n");
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("Chưa có code để chạy");
  await openWith(page, "int main(){}\n//" + "x".repeat(70_000));
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("Code quá dài");
  await openWith(page, "int main(){}\n", "1 ".repeat(40_000));
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("Input quá dài");
  expect(posted).toBe(0);
});

test("API lỗi: mất kết nối, quá tải, vượt giới hạn, chỉ xem", async ({ page }) => {
  const errors = watchErrors(page, [/Failed to load resource/]);
  await openWith(page, "int main(){}\n");
  await page.route("**/api/v1/runs", (r) => r.fulfill({ status: 502, body: "Bad Gateway" }));
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("Máy chủ API chưa chạy");
  await page.unroute("**/api/v1/runs");
  await page.route("**/api/v1/runs", (r) =>
    r.fulfill({ status: 429, headers: { "Retry-After": "120", "Content-Type": "application/json" }, body: JSON.stringify({ error: { code: "rate_limited", message: "x", retry_after: 120 } }) }),
  );
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("quá nhiều lần");
  await expect(page.locator(".banner.err")).toContainText("120 giây");
  await page.unroute("**/api/v1/runs");
  await page.route("**/api/v1/runs", (r) => r.abort("connectionrefused"));
  await run(page);
  await expect(page.locator(".banner.err")).toContainText("Không kết nối được");
  await page.unroute("**/api/v1/runs");
  // chỉ xem: nút Chạy tắt
  await page.route("**/api/v1/config", async (r) => {
    const res = await r.fetch();
    r.fulfill({ response: res, json: { ...(await res.json()), read_only: true } });
  });
  await page.reload();
  await expect(page.locator(".banner.warn")).toContainText("chế độ chỉ xem");
  await expect(page.locator("header button.primary")).toBeDisabled();
  expect(errors).toEqual([]);
});

test("SSE hỏng thì chuyển sang hỏi định kỳ", async ({ page }) => {
  await openWith(page, "#include <cstdio>\nint main() {\n    int unique_sse_test = 42;\n    printf(\"%d\\n\", unique_sse_test);\n}\n// " + Date.now());
  await page.route("**/events", (r) => r.fulfill({ status: 503, body: "" }));
  await run(page);
  await expect(page.locator(".viewer")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.locator(".io pre").nth(1)).toHaveText("42\n", { useInnerText: true });
});
