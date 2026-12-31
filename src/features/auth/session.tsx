// Restores session identity and clears account-scoped state on logout or expiration.
import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { JSX, ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, bindApiSession } from "../../shared/api/client";
import { config } from "../../shared/config";
import type { Identity } from "../../shared/api/types";
import type { Permission } from "../../shared/contract";
import { fetchMe, login } from "./api";

type SessionState =
  | { status: "loading" }
  | { status: "guest" }
  | { status: "error"; error: unknown }
  | { status: "ready"; identity: Identity };
type Session = SessionState & {
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => void;
  hasPermission: (permission: Permission) => boolean;
  retry: () => void;
};
const SessionContext = createContext<Session | null>(null);
const storageKey = config.isDemo ? "bayan.demo.session" : "bayan.session";

export function SessionProvider({ children }: { children: ReactNode }): JSX.Element {
  const queries = useQueryClient();
  const [initialToken] = useState(() => readToken());
  const token = useRef(initialToken);
  const active = useRef<AbortController | null>(null);
  const [state, setState] = useState<SessionState>(
    initialToken ? { status: "loading" } : { status: "guest" },
  );
  const [restoreAttempt, setRestoreAttempt] = useState(0);

  useEffect(() => {
    const detach = bindApiSession({
      token: () => token.current,
      onExpired: (expiredToken) => {
        if (token.current !== expiredToken) return;
        token.current = null;
        writeToken(null);
        queries.clear();
        setState({ status: "guest" });
      },
    });
    return detach;
  }, [queries]);

  useEffect(() => {
    if (!token.current) return;
    const controller = new AbortController();
    const restoringToken = token.current;
    void fetchMe(controller.signal).then(
      (identity) => {
        if (!controller.signal.aborted && restoringToken === token.current)
          setState({ status: "ready", identity });
      },
      (error: unknown) => {
        if (!controller.signal.aborted && restoringToken === token.current) {
          if (error instanceof ApiError && error.status === 401) return;
          setState({ status: "error", error });
        }
      },
    );
    return () => controller.abort();
  }, [restoreAttempt]);

  useEffect(() => () => active.current?.abort(), []);

  function signOut(): void {
    active.current?.abort();
    token.current = null;
    writeToken(null);
    queries.clear();
    setState({ status: "guest" });
  }

  async function signIn(email: string, password: string): Promise<void> {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    const response = await login(email.trim(), password, controller.signal);
    if (controller.signal.aborted) return;
    queries.clear();
    token.current = response.access_token;
    writeToken(response.access_token);
    setState({ status: "ready", identity: { user: response.user, tenant: response.tenant } });
  }

  return (
    <SessionContext
      value={{
        ...state,
        signIn,
        signOut,
        hasPermission: (permission) =>
          state.status === "ready" && state.identity.user.permissions.includes(permission),
        retry: () => {
          setState({ status: "loading" });
          setRestoreAttempt((attempt) => attempt + 1);
        },
      }}
    >
      {children}
    </SessionContext>
  );
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("SessionProvider is missing.");
  return session;
}

function readToken(): string | null {
  try {
    return sessionStorage.getItem(storageKey);
  } catch {
    return null;
  }
}

function writeToken(value: string | null): void {
  try {
    if (value) sessionStorage.setItem(storageKey, value);
    else sessionStorage.removeItem(storageKey);
  } catch {
    // Session remains in memory when browser storage is unavailable.
  }
}
