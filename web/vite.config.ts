import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: `npm run dev` phục vụ ở http://localhost:5173 và chuyển /api tới API ở cổng 8000.
// Production: `npm run build` ra dist/ tĩnh, Caddy phục vụ cùng origin với API (web/Caddyfile).
export default defineConfig({
  plugins: [react()],
  server: {
    fs: { allow: [".."] }, // ví dụ lấy từ ../samples
    proxy: { "/api": { target: process.env.CPVIZ_API ?? "http://127.0.0.1:8000", changeOrigin: false } },
  },
  build: {
    target: "es2022",
    chunkSizeWarningLimit: 4500, // Monaco lớn, được tách chunk riêng và chỉ tải ở trang editor
  },
});
