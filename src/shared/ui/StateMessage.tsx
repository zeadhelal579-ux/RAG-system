// Presents loading, empty, and error feedback with an optional recovery action.
import type { JSX, ReactNode } from "react";
import { ApiError } from "../api/client";
import { ar } from "../i18n/ar";
import { Button } from "./Button";
import { Icon } from "./Icon";

type Props = {
  kind: "loading" | "empty" | "error";
  title?: string;
  body?: string;
  error?: unknown;
  retry?: () => void;
  children?: ReactNode;
};
export function StateMessage({ kind, title, body, error, retry, children }: Props): JSX.Element {
  const failure = error instanceof ApiError ? error : undefined;
  const heading =
    title ??
    (kind === "loading"
      ? ar.common.loading
      : failure
        ? ar.errors[failure.code]
        : ar.errors.INTERNAL_ERROR);
  return (
    <section className={`state state--${kind}`} role={kind === "error" ? "alert" : "status"}>
      <span className="state-icon">
        {kind === "loading" ? (
          <span className="spinner" />
        ) : (
          <Icon name={kind === "error" ? "alert" : "file"} size={23} />
        )}
      </span>
      <strong>{heading}</strong>
      {body && <p>{body}</p>}
      {failure?.requestId && (
        <small>
          {ar.common.requestId} <bdi>{failure.requestId}</bdi>
        </small>
      )}
      {retry && (
        <Button onClick={retry}>
          <Icon name="refresh" size={15} />
          {ar.common.retry}
        </Button>
      )}
      {children}
    </section>
  );
}
