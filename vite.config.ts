// Configures the frontend build and component test runtime.
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ command, isPreview, mode }) => {
  const env = loadEnv(mode, process.cwd(), "BAYAN_");
  const isLocalDev = command === "serve" && !isPreview && mode === "development";
  const demoEmail = env.BAYAN_LOCAL_DEMO_EMAIL;
  const demoPassword = env.BAYAN_LOCAL_DEMO_PASSWORD;
  const localDemo =
    isLocalDev && demoEmail && demoPassword ? { email: demoEmail, password: demoPassword } : null;

  return {
    plugins: [react(), tailwindcss()],
    define: { __BAYAN_LOCAL_DEMO__: JSON.stringify(localDemo) },
    server: {
      cors: false,
      proxy: {
        "^/api(?:/|$|\\?)": {
          target: env.BAYAN_API_PROXY_TARGET || "http://127.0.0.1:8000",
          rewrite: (path) => path.replace(/^\/api\/?/, "/"),
          configure: (proxy) => {
            proxy.on("proxyReq", (request) => {
              request.removeHeader("X-Forwarded-For");
              request.removeHeader("X-Forwarded-Proto");
            });
          },
        },
      },
    },
    test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"] },
  };
});
