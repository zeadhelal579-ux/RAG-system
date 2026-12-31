// Declares V1 routes and loads feature bundles on demand.
import { Component, lazy, Suspense } from "react";
import type { JSX, ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router";
import { ar } from "../shared/i18n/ar";
import { Button } from "../shared/ui/Button";
import { StateMessage } from "../shared/ui/StateMessage";
import { AppLayout } from "./AppLayout";
import { GuestOnly, LandingRedirect, RequireAuth, RequirePermission } from "./guards";

const LoginPage = lazy(() =>
  import("../features/auth/LoginPage").then((module) => ({ default: module.LoginPage })),
);
const ChatPage = lazy(() =>
  import("../features/chat/ChatPage").then((module) => ({ default: module.ChatPage })),
);
const DocumentsPage = lazy(() =>
  import("../features/documents/DocumentsPage").then((module) => ({
    default: module.DocumentsPage,
  })),
);
const ReviewPage = lazy(() =>
  import("../features/review/ReviewPage").then((module) => ({ default: module.ReviewPage })),
);

export function AppRoutes(): JSX.Element {
  const { pathname } = useLocation();
  return (
    <RouteBoundary key={pathname}>
      <Suspense
        fallback={
          <div className="center-page">
            <StateMessage kind="loading" />
          </div>
        }
      >
        <Routes>
          <Route
            path="/login"
            element={
              <GuestOnly>
                <LoginPage />
              </GuestOnly>
            }
          />
          <Route
            path="/"
            element={
              <RequireAuth>
                <LandingRedirect />
              </RequireAuth>
            }
          />
          <Route
            element={
              <RequireAuth>
                <AppLayout />
              </RequireAuth>
            }
          >
            <Route
              path="/chat"
              element={
                <RequirePermission permission="ask_data">
                  <ChatPage />
                </RequirePermission>
              }
            />
            <Route
              path="/documents"
              element={
                <RequirePermission permission="view_documents">
                  <DocumentsPage />
                </RequirePermission>
              }
            />
            <Route
              path="/documents/:document_id/review"
              element={
                <RequirePermission permission="review_extractions">
                  <ReviewPage />
                </RequirePermission>
              }
            />
            <Route
              path="*"
              element={
                <StateMessage kind="empty" title={ar.empty.notFound}>
                  <Link to="/" className="button button--secondary">
                    {ar.common.home}
                  </Link>
                </StateMessage>
              }
            />
          </Route>
        </Routes>
      </Suspense>
    </RouteBoundary>
  );
}

class RouteBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="center-page">
        <StateMessage kind="error" title={ar.empty.unavailable}>
          <Button onClick={() => window.location.reload()}>{ar.common.retry}</Button>
        </StateMessage>
      </main>
    );
  }
}
