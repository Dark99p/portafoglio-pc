/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    // PORTAFOGLIO_MOTORE: un motore su un'altra porta (prove accanto all'app aperta); di solito 8765
    proxy: { "/api": process.env.PORTAFOGLIO_MOTORE ?? "http://127.0.0.1:8765" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
  },
});
