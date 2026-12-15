import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const target = "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react()],
  // GitHub Pages serves the browser demo from /journeyguard-ai/
  base: process.env.VITE_DEMO === "1" ? "/journeyguard-ai/" : "/",
  server: {
    port: 5173,
    proxy: { "/api": target, "/mock-pay": target, "/mock-ml": target, "/mock-llm": target, "/mock-notify": target },
  },
});
