// Mounts the Bayan workspace with local Arabic fonts and shared styles.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import "@fontsource/cairo/arabic-400.css";
import "@fontsource/cairo/arabic-600.css";
import "@fontsource/cairo/arabic-700.css";
import "@fontsource/cairo/arabic-900.css";
import "@fontsource/cairo/latin-400.css";
import "@fontsource/cairo/latin-700.css";
import "./styles/index.css";
import { AppProviders } from "./app/providers";
import { AppRoutes } from "./app/router";

const root = document.getElementById("root");
if (!root) throw new Error("The app root is missing.");
const router = createBrowserRouter([{ path: "*", element: <AppRoutes /> }]);
createRoot(root).render(
  <StrictMode>
    <AppProviders>
      <RouterProvider router={router} />
    </AppProviders>
  </StrictMode>,
);
