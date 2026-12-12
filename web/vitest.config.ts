import { defineConfig } from "vitest/config";

// Unit test (src/__tests__). Test trình duyệt ở e2e/ chạy bằng Playwright (npm run e2e).
export default defineConfig({
  test: { include: ["src/**/*.test.ts"], environment: "node" },
});
