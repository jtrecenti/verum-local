import { fileURLToPath } from "node:url";
import tailwind from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const servidor = process.env.VERUM_SERVIDOR ?? "http://127.0.0.1:8321";

export default defineConfig({
  plugins: [react(), tailwind()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // sem trocar o Host: o servidor confere se ele combina com o Origin
  server: { proxy: { "/api": { target: servidor, changeOrigin: false } } },
  test: { include: ["src/**/*.test.ts"] },
});
