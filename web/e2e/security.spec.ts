// Dữ liệu không tin cậy (code, output, giá trị biến, lỗi biên dịch) chỉ hiện dạng chữ; CSP chặn script lạ;
// app không gọi tới origin nào khác.
import { expect, test } from "@playwright/test";
import { runCode, watchErrors } from "./helpers";

const XSS = `<img src=x onerror="window.__pwned=1">`;

test("chuỗi HTML trong output, biến, lỗi dịch hiện nguyên văn", async ({ page, baseURL }) => {
  const errors = watchErrors(page);
  const foreign: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith(baseURL!) && !r.url().startsWith("data:") && !r.url().startsWith("blob:")) foreign.push(r.url());
  });
  const code = `#include <bits/stdc++.h>
using namespace std;
int main() {
    string s = "${XSS.replace(/"/g, '\\"')}";
    map<string, string> m;
    m[s] = "</script><script>window.__pwned=2</script>";
    cout << s << "\\n";
    return 0;
}
// ${Date.now()}
`;
  await runCode(page, code);
  await expect(page.locator(".viewer")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.locator(".io pre").nth(1)).toContainText(XSS);
  await expect(page.locator(".vars").first()).toContainText("</script><script>");
  await expect(page.locator(".code")).toContainText(`string s = "<img src=x`);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  expect(await page.locator("img[src=x]").count()).toBe(0);

  await runCode(page, `int main() { ${XSS} }\n// ${Date.now()}\n`);
  // kiểm tra tiêu đề trước: nếu hỏng, thông báo lỗi cho thấy app đang hiện gì
  await expect(page.locator(".banner.err")).toContainText("Lỗi dịch (CE)");
  await expect(page.locator(".banner.err pre")).toContainText("<img");
  expect(await page.locator("img[src=x]").count()).toBe(0);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  expect(foreign).toEqual([]);
  expect(errors).toEqual([]);
});

test("header bảo mật và CSP", async ({ request }) => {
  const res = await request.get("/vi/");
  const csp = res.headers()["content-security-policy"];
  expect(csp).toContain("script-src 'self'");
  expect(csp).toContain("frame-ancestors 'none'");
  expect(res.headers()["x-content-type-options"]).toBe("nosniff");
  expect(res.headers()["server"]).toBeUndefined();
  const asset = (await res.text()).match(/\/assets\/[\w.-]+\.js/)![0];
  const a = await request.get(asset);
  expect(a.headers()["cache-control"]).toContain("immutable");
  expect(res.headers()["cache-control"]).toBe("no-cache");
});

test("SSE đi qua Caddy không bị gom (sự kiện đầu tới ngay)", async ({ request, baseURL }) => {
  const r = await request.post("/api/v1/runs", { data: { code: "int main(){}\n// sse " + Date.now(), stdin: "" } });
  const { id } = await r.json();
  const t0 = Date.now();
  const res = await fetch(`${baseURL}/api/v1/runs/${id}/events`);
  const reader = res.body!.getReader();
  const { value } = await reader.read();
  expect(new TextDecoder().decode(value)).toMatch(/event: (queued|running|done)/);
  expect(Date.now() - t0).toBeLessThan(3000);
  await reader.cancel();
});
