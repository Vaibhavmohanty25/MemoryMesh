import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const { MEMORYMESH_API_PORT } = loadEnv(mode, "..", "MEMORYMESH_API_PORT");
  const backend = `http://127.0.0.1:${MEMORYMESH_API_PORT || "8000"}`;
  return {
    base: "/dashboard/",
    server: {
      proxy: {
        "/api": backend,
        "/health": backend,
        "/docs": backend,
        "/openapi.json": backend,
      },
    },
  };
});
