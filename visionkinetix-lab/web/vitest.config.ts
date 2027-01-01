import path from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@sports": path.join(import.meta.dirname, "../sports"), "@content": path.join(import.meta.dirname, "../content"), "@": path.join(import.meta.dirname, "src") } },
  test: { include: ["tests/**/*.test.ts"] },
});
