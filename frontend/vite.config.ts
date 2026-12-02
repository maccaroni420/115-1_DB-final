import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// 開發時由 Vite 把 /api 轉給後端，前端程式一律呼叫相對路徑 /api/...
// 在 Docker 容器內執行時以 VITE_API_PROXY 指向主機上的後端。
const apiTarget = process.env.VITE_API_PROXY ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": { target: apiTarget, changeOrigin: true } },
    // Windows 目錄掛進容器時收不到檔案變更事件，需改用輪詢
    watch: process.env.VITE_USE_POLLING ? { usePolling: true, interval: 500 } : undefined,
  },
});
