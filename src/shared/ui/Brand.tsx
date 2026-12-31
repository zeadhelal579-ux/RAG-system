// Displays the product mark and its workspace name.
import type { JSX } from "react";
import { ar } from "../i18n/ar";
import { Icon } from "./Icon";

export function Brand(): JSX.Element {
  return (
    <div className="brand">
      <span className="brand-mark">
        <Icon name="layers" size={24} />
      </span>
      <span>
        <strong>{ar.app.name}</strong>
        <small>{ar.app.subtitle}</small>
      </span>
    </div>
  );
}
