// Reads public runtime settings once before requests or formatting.
const env = import.meta.env;
const isDemo = import.meta.env.MODE !== "test";
const apiBase = (isDemo ? "/api" : env.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");
const timezone = env.VITE_APP_TIMEZONE || "Africa/Cairo";

if (!apiBase.startsWith("/") && !/^https?:\/\//.test(apiBase)) {
  throw new Error("VITE_API_BASE_URL must be an absolute HTTP URL or a root-relative path.");
}
if (apiBase.startsWith("//")) throw new Error("VITE_API_BASE_URL must specify a trusted origin.");
new Intl.DateTimeFormat("en", { timeZone: timezone });

export const config = Object.freeze({
  isDemo,
  localDemo: __BAYAN_LOCAL_DEMO__,
  apiBase,
  timezone,
  uploadMaxBytes: 10 * 1024 * 1024,
  pollMs: 3000,
});
