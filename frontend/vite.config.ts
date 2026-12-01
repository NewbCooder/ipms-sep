import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Tailwind runs through PostCSS (postcss.config.js).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Send API calls to the FastAPI backend during development.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
