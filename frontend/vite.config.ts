import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The backend allows exactly this address in CORS, so a silent switch to another port
    // would break every request. Better to fail loudly.
    strictPort: true,
  },
});
