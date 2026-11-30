import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.NEUROVA_BACKEND ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": backend,
      "/health": backend,
      "/metrics": backend,
      "/ws": { target: backend.replace(/^http/, "ws"), ws: true },
    },
  },
  // ONNX Runtime ships its own WASM loader; let it load files from /vad/ as-is.
  optimizeDeps: { exclude: ["onnxruntime-web"] },
  build: { target: "es2022", chunkSizeWarningLimit: 1200 },
});
