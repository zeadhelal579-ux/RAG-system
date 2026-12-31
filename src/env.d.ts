// Declares public Vite frontend settings.
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_APP_TIMEZONE?: string;
}

declare const __BAYAN_LOCAL_DEMO__: Readonly<{ email: string; password: string }> | null;
