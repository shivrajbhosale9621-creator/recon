import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/ask": "http://localhost:8000", "/rules": "http://localhost:8000" } },
});
