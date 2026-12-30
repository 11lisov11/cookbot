import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        app: "index.html",
        pitch: "pitch/index.html"
      }
    }
  },
  server: {
    port: 5173,
    strictPort: false
  }
});
