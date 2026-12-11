import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Set BASE_PATH to build for a sub-path such as /<repo>/; the live site is served from /.
export default defineConfig({
  base: process.env.BASE_PATH ?? "/",
  plugins: [react()],
  worker: { format: "es" },
  test: {
    include: ["src/**/*.test.ts"],
    // The statistical sampler tests draw millions of points; a busy laptop needs the headroom.
    testTimeout: 30_000,
    environment: "node",
  },
});
