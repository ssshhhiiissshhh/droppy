import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    // Vite 6 по умолчанию блокирует запросы с не-локальных хостов.
    // Разрешаем всё, чтобы можно было выставить dev-сервер через ngrok/cloudflared.
    // В прод деплоим build, тут этот параметр не используется.
    allowedHosts: true,
    // Прокси для API: чтобы не нужен был второй ngrok-туннель к бэкенду —
    // фронт и бэк ходят через один и тот же хост (vite). Бонусом отпадает CORS.
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
