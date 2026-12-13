// Mọi ví dụ có sẵn chạy được trọn vẹn, đi tới bước cuối thì stdout đúng.
import { expect, test } from "@playwright/test";
import { stdoutPane, stepInput, watchErrors } from "./helpers";

const EXPECTED: Record<string, string | RegExp> = {
  sum: "Tong: 13\nLon nhat: 7\n",
  binary_search: "5\n",
  bubble_sort: "1 2 3 4 5 8 \n",
  fibonacci_memo: "13\n",
  lcs: "4\n",
  grid_bfs: /^\d+\n$/,
  segment_tree: "6\n14\n",
  dsu_fenwick: "1 15\n",
  dijkstra: /^0 \d+ \d+ \d+ \n$/,
  lis: "4\n",
  divide_by_zero: "",
};

for (const [id, out] of Object.entries(EXPECTED)) {
  test(`ví dụ ${id}`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/vi/");
    await page.locator("header select").first().selectOption(id);
    await page.locator("header button.primary").click();
    await expect(page.locator(".viewer")).toBeVisible({ timeout: 60_000 });
    await page.keyboard.press("End");
    if (typeof out === "string") await expect(stdoutPane(page)).toHaveText(out, { useInnerText: true });
    else await expect(stdoutPane(page)).toHaveText(out);
    if (id === "divide_by_zero") {
      await expect(page.locator(".banner.err")).toContainText("dòng 11");
      await expect(page.locator(".code .ln.err")).toHaveAttribute("data-line", "11");
    }
    if (id === "segment_tree") await expect(page.locator("svg.tree .node")).not.toHaveCount(0);
    if (id === "dsu_fenwick") {
      await expect(page.locator(".sem")).toHaveCount(2);
      // bit[] còn toàn 0 nên bị cắt đuôi; các ô đệm 0 không được tô vàng như vừa đổi
      await stepInput(page).fill("12");
      await stepInput(page).press("Enter");
      await expect(page.locator(".sem").nth(1).locator(".cell")).toHaveCount(6);
      await expect(page.locator(".sem").nth(1).locator(".cell.chg")).toHaveCount(0);
    }
    if (id === "lcs") await expect(page.locator("table.table2d")).toBeVisible();
    expect(errors).toEqual([]);
  });
}
