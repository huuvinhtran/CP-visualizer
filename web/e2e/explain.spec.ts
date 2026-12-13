// Giải thích AI (bước 6). compose.yml bật CPVIZ_AI_FAKE=1 khi không có khoá Claude, nên câu trả
// lời cố định và test không tốn tiền.
import { expect, test } from "@playwright/test";
import { openWith, run, runCode, watchErrors } from "./helpers";

const CODE = "#include <bits/stdc++.h>\nusing namespace std;\nint main() {\n    int a, b;\n    cin >> a >> b;\n    cout << a + b << \"\\n\";\n}\n";

test("hỏi đồng ý một lần, hiện từng đoạn, trích dòng tô code, chỉ bình chọn được một lần", async ({ page }) => {
  const errors = watchErrors(page);
  await runCode(page, CODE + "// ai " + Date.now(), "3 4");
  const panel = page.getByTestId("explain");
  await expect(panel).toContainText("AI có thể sai");
  await panel.getByRole("button", { name: "✨ Giải thích" }).click();

  const consent = panel.getByRole("dialog", { name: "Gửi code cho AI" });
  await expect(consent).toContainText("Anthropic");
  await expect(consent).toContainText("dưới 16 tuổi");
  await consent.getByRole("button", { name: "Đồng ý và giải thích" }).click();

  await expect(panel.locator(".explain-text p").first()).toContainText("Chương trình bắt đầu ở");
  await expect(panel.locator(".explain-text p")).toHaveCount(2);
  await expect(panel).toContainText("Giải thích do AI viết, có thể sai.");

  await panel.getByRole("button", { name: "dòng 1", exact: true }).hover();
  await expect(page.locator('.code .ln.ev[data-line="1"]')).toBeVisible();

  await panel.getByRole("button", { name: "Giải thích này hữu ích" }).click();
  await expect(panel).toContainText("Cảm ơn bạn!");
  await expect(panel.getByRole("button", { name: "Giải thích này chưa tốt" })).toBeDisabled();

  await page.reload();
  await run(page);
  const again = page.getByTestId("explain");
  await again.getByRole("button", { name: "✨ Giải thích" }).click();
  await expect(again.getByRole("dialog")).toHaveCount(0);
  await expect(again.locator(".explain-text p").first()).toContainText("Chương trình bắt đầu ở");
  expect(errors).toEqual([]);
});

test("giao diện tiếng Anh nhận giải thích tiếng Anh, kể cả khi code lỗi dịch", async ({ page }) => {
  const errors = watchErrors(page);
  await openWith(page, "int main() {\n    int x = ;\n}\n// " + Date.now(), "");
  await page.evaluate(() => localStorage.setItem("cpviz_ai_consent_v1", "yes"));
  await page.goto("/en/");
  await expect(page.locator(".monaco-editor").first()).toBeVisible();
  await run(page);
  const panel = page.getByTestId("explain");
  await panel.getByRole("button", { name: "✨ Explain" }).click();
  await expect(panel.locator(".explain-text p").first()).toContainText("This program starts at");
  expect(errors).toEqual([]);
});
