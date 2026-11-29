import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The bundle is served by the API process itself, so no dev proxy is required at run time.
// During development the proxy target comes from the environment to avoid hard-coded hosts.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  server: {
    proxy: {
      "/api": { target: process.env.API_ORIGIN ?? "http://[::1]:8000", changeOrigin: true },
    },
  },
});
