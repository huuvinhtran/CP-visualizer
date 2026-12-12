// Test end-to-end trên app ĐANG CHẠY (docker compose up, xem docs/chay-thu.md):
//   npm run e2e                                   # mặc định http://localhost:8080
//   E2E_BASE_URL=http://localhost:5173 npm run e2e
//   CHROME_PATH=/usr/bin/google-chrome npm run e2e  # dùng Chrome có sẵn thay cho trình duyệt của Playwright
import { defineConfig, devices } from "@playwright/test";

const launchOptions = process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH, args: ["--no-sandbox"] } : {};

export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  expect: { timeout: 30_000 },
  fullyParallel: true,
  workers: 2,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8080",
    launchOptions,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, launchOptions }, testIgnore: /mobile|queue/ },
    { name: "mobile", use: { ...devices["Pixel 7"], launchOptions }, testMatch: /mobile/ },
    // Test hàng đợi cố ý làm worker bận (vòng lặp vô hạn tới giới hạn thời gian), nên chạy riêng
    // sau cùng để không làm chậm hay đổi kết quả các test khác.
    {
      name: "queue",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, launchOptions },
      testMatch: /queue/,
      dependencies: ["desktop", "mobile"],
    },
  ],
});
