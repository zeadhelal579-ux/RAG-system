// Labels document states using consistent status colors and icons.
import type { JSX } from "react";
import { ar } from "../i18n/ar";
import type { DocumentStatus } from "../contract";
import { Icon } from "./Icon";

export function Badge({ status }: { status: DocumentStatus }): JSX.Element {
  const icon =
    status === "approved" || status === "indexed"
      ? "check"
      : status === "failed" || status === "rejected"
        ? "alert"
        : "clock";
  return (
    <span className={`badge badge--${status}`}>
      <Icon name={icon} size={13} />
      {ar.status[status]}
    </span>
  );
}
