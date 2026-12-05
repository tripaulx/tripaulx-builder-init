/**
 * Vite build of the public site: React islands, plain TypeScript modules and
 * Tailwind, mounted by Django templates ({% vite_entry %}, see docs/frontend.md).
 *
 * The TypeScript sources stay here and are never published:
 * - output goes to ../static_build/: hashed files in assets/ (the only folder
 *   in STATICFILES_DIRS, served at /static/app/assets/) and the manifest in
 *   .vite/manifest.json, which Django reads and never publishes;
 * - production builds carry NO source maps (a map holds the original source);
 *   the development watch build keeps inline maps for debugging only.
 *
 * Add an entry per island or page module in `input`.
 */
import { resolve } from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig(({ command, mode }) => ({
  // Built files live under /static/app/; the dev server serves from its root.
  base: command === "build" ? "/static/app/" : "/",
  plugins: [react(), tailwindcss()],
  publicDir: false,
  resolve: { alias: { "@": resolve(import.meta.dirname, "src") } },
  server: { port: 5173, strictPort: true, origin: "http://localhost:5173", cors: true },
  build: {
    outDir: resolve(import.meta.dirname, "../static_build"),
    emptyOutDir: true,
    manifest: true,
    sourcemap: mode === "production" ? false : "inline",
    target: "es2022",
    rollupOptions: {
      input: {
        site: resolve(import.meta.dirname, "src/styles/site.css"),
        greeting: resolve(import.meta.dirname, "src/islands/greeting.tsx"),
      },
    },
  },
}));
