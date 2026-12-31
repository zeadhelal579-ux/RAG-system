// Registers DOM matchers and cleans up rendered components.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

Object.defineProperties(HTMLDialogElement.prototype, {
  showModal: {
    value(this: HTMLDialogElement) {
      this.open = true;
    },
    configurable: true,
  },
  close: {
    value(this: HTMLDialogElement) {
      this.open = false;
    },
    configurable: true,
  },
});

afterEach(cleanup);
