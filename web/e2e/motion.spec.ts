// Hoạt ảnh theo bước (specs/008-animated-viewer): đổi chỗ thì ô trượt, nhảy xa thì đổi ngay,
// reduced motion thì không có hoạt ảnh nào; dòng "Bước này" kể đúng thay đổi của bước.
import { expect, test, type Page } from "@playwright/test";
import { stepInput, watchErrors } from "./helpers";

async function countAnimations(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __anims: number };
    w.__anims = 0;
    const orig = Element.prototype.animate;
    Element.prototype.animate = function (...args: Parameters<Element["animate"]>) {
      w.__anims++;
      return orig.apply(this, args);
    };
  });
}

const anims = (page: Page) => page.evaluate(() => (window as unknown as { __anims: number }).__anims);

async function openExample(page: Page, id: string) {
  await page.goto("/vi/");
  await page.locator("header select").first().selectOption(id);
  await page.locator("header button.primary").click();
  await expect(page.locator(".viewer")).toBeVisible({ timeout: 60_000 });
}

// đi từng bước như người dùng (cách nhau quá 90 ms, nhanh hơn thì app coi là giữ phím và không animate)
async function stepUntil(page: Page, text: string, max = 60) {
  const narration = page.locator(".narration");
  for (let i = 0; i < max; i++) {
    const before = await anims(page);
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(150);
    if ((await narration.innerText()).includes(text)) return (await anims(page)) - before;
  }
  throw new Error(`không tới được bước có "${text}"`);
}

test("đổi chỗ trong bubble sort: hai ô trượt, dòng Bước này ghi rõ; End thì đổi ngay", async ({ page }) => {
  const errors = watchErrors(page);
  await countAnimations(page);
  await openExample(page, "bubble_sort");
  const created = await stepUntil(page, "Đổi chỗ");
  await expect(page.locator(".narration")).toContainText("Đổi chỗ a[0] và a[1]");
  await expect(page.locator(".viewer")).toHaveAttribute("data-motion", "on");
  expect(created).toBeGreaterThanOrEqual(2);
  await expect(page.locator("table.vars .cell.chg")).toHaveCount(2);

  await page.waitForTimeout(500);
  const before = await anims(page);
  await page.keyboard.press("End");
  await expect(page.locator(".viewer")).toHaveAttribute("data-motion", "off");
  expect(await anims(page)).toBe(before);
  expect(errors).toEqual([]);
});

test("dòng Bước này khi gọi hàm và khi in ra", async ({ page }) => {
  const errors = watchErrors(page);
  await openExample(page, "dsu_fenwick");
  await stepInput(page).fill("12");
  await stepInput(page).press("Enter");
  await expect(page.locator(".narration")).toContainText("Gọi find(x = 3)");
  await stepInput(page).blur();
  await page.keyboard.press("End");
  await expect(page.locator(".narration")).toContainText('In ra "1 15\\n"');
  expect(errors).toEqual([]);
});

test.describe("giảm chuyển động", () => {
  test.use({ reducedMotion: "reduce" });

  test("không tạo hoạt ảnh nào, nội dung vẫn đủ", async ({ page }) => {
    const errors = watchErrors(page);
    await countAnimations(page);
    await openExample(page, "bubble_sort");
    await stepUntil(page, "Đổi chỗ");
    await expect(page.locator(".narration")).toContainText("Đổi chỗ a[0] và a[1]");
    await expect(page.locator(".viewer")).toHaveAttribute("data-motion", "off");
    expect(await anims(page)).toBe(0);
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    expect(errors).toEqual([]);
  });
});

test("màn hình chờ kiểu online judge: giai đoạn đang làm ghi rõ, dấu không đè lên chữ", async ({ page }) => {
  // API giả giữ lượt chạy ở bước xếp hàng: lượt thật xong quá nhanh để kiểm tra màn hình chờ
  await page.route("**/api/v1/runs", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ json: { id: "r1", state: "queued", cached: false, events_url: "/api/v1/runs/r1/events", url: "/api/v1/runs/r1" } })
      : route.continue(),
  );
  await page.route("**/api/v1/runs/r1/events", (route) => route.abort());
  await page.route("**/api/v1/runs/r1", (route) =>
    route.fulfill({ json: { id: "r1", state: "queued", queue_position: 2, result: null, techniques: null, trace_url: null } }),
  );
  await page.goto("/vi/");
  await page.locator("header button.primary").click();
  const items = page.locator(".status.judge li");
  await expect(items).toHaveCount(4);
  await expect(items.nth(1)).toHaveAttribute("aria-current", "step");
  await expect(items.nth(1)).toContainText("còn 2 lượt");
  for (let i = 0; i < 4; i++) {
    const mark = await items.nth(i).locator("> span").first().boundingBox();
    const label = await items.nth(i).locator("> span").nth(1).boundingBox();
    expect(mark!.x + mark!.width).toBeLessThanOrEqual(label!.x);
  }
});
