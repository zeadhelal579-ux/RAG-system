// Implements route access and permission-aware landing behavior.
import type { JSX, ReactNode } from "react";
import { Link, Navigate } from "react-router";
import { useSession } from "../features/auth/session";
import type { Permission } from "../shared/contract";
import { ar } from "../shared/i18n/ar";
import { Button } from "../shared/ui/Button";
import { StateMessage } from "../shared/ui/StateMessage";

export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const session = useSession();
  if (session.status === "guest") return <Navigate to="/login" replace />;
  if (session.status !== "ready") return <SessionStatus />;
  return <>{children}</>;
}

export function GuestOnly({ children }: { children: ReactNode }): JSX.Element {
  const session = useSession();
  if (session.status === "ready") return <LandingRedirect />;
  if (session.status !== "guest") return <SessionStatus />;
  return <>{children}</>;
}

export function LandingRedirect(): JSX.Element {
  const session = useSession();
  if (session.hasPermission("ask_data")) return <Navigate to="/chat" replace />;
  if (session.hasPermission("view_documents")) return <Navigate to="/documents" replace />;
  return (
    <main className="center-page">
      <StateMessage kind="empty" title={ar.empty.noAccess}>
        <Button onClick={session.signOut}>{ar.app.logout}</Button>
      </StateMessage>
    </main>
  );
}

export function RequirePermission({
  permission,
  children,
}: {
  permission: Permission;
  children: ReactNode;
}): JSX.Element {
  const session = useSession();
  return session.hasPermission(permission) ? (
    <>{children}</>
  ) : (
    <StateMessage kind="error" title={ar.empty.forbidden}>
      <Link to="/" className="button button--secondary">
        {ar.common.home}
      </Link>
    </StateMessage>
  );
}

function SessionStatus(): JSX.Element {
  const session = useSession();
  return (
    <main className="center-page">
      {session.status === "error" ? (
        <StateMessage kind="error" error={session.error} retry={session.retry}>
          <Button variant="ghost" onClick={session.signOut}>
            {ar.app.logout}
          </Button>
        </StateMessage>
      ) : (
        <StateMessage kind="loading" />
      )}
    </main>
  );
}
