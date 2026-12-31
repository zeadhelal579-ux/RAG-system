// Opens an accessible modal panel with native focus containment and Escape handling.
import { useEffect, useId, useRef } from "react";
import type { JSX, ReactNode } from "react";
import { ar } from "../i18n/ar";
import { Button } from "./Button";
import { Icon } from "./Icon";

type Props = { title: string; onClose: () => void; children: ReactNode };
export function Drawer({ title, onClose, children }: Props): JSX.Element {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    const trigger = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus({ preventScroll: true });
    };
  }, []);

  return (
    <dialog
      className="drawer"
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <header className="drawer-heading">
        <h2 id={titleId}>{title}</h2>
        <Button
          className="icon-button"
          variant="ghost"
          aria-label={ar.common.close}
          onClick={onClose}
        >
          <Icon name="x" />
        </Button>
      </header>
      <div className="drawer-body">{children}</div>
    </dialog>
  );
}
