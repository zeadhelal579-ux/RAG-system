// Applies the workspace button variants to native button controls.
import type { ComponentProps, JSX } from "react";
type Props = ComponentProps<"button"> & { variant?: "primary" | "secondary" | "ghost" | "danger" };

export function Button({
  variant = "secondary",
  className = "",
  type = "button",
  ...props
}: Props): JSX.Element {
  return (
    <button {...props} type={type} className={`button button--${variant} ${className}`.trim()} />
  );
}
