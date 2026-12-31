// Formats financial decimals without converting them to floating-point numbers.
import { config } from "./config";

const dateDisplay = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  dateStyle: "medium",
  timeZone: config.timezone,
});
const timestampDisplay = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: config.timezone,
});
const dateOnlyDisplay = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  dateStyle: "medium",
  timeZone: "UTC",
});
const decimalPattern = /^(-?)(\d+)(?:\.(\d+))?$/;

export function formatDecimal(value: string, min = 0): string {
  const match = decimalPattern.exec(value);
  if (!match) return value;
  const [, sign, integer = "", fraction = ""] = match;
  const fractionText = fraction.replace(/0+$/, "").padEnd(min, "0");
  return `${sign}${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}${fractionText ? "." + fractionText : ""}`;
}

export function formatMoney(value: string, currency = "EGP"): string {
  return `${formatDecimal(value, 2)} ${currency === "EGP" ? "ج.م" : currency}`;
}

export function formatDate(value: string): string {
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.getTime())) return value;
  return (/^\d{4}-\d{2}-\d{2}$/.test(value) ? dateOnlyDisplay : dateDisplay).format(parsed);
}

export function formatTimestamp(value: string): string {
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime()) ? timestampDisplay.format(parsed) : value;
}

export function formatSize(bytes: number): string {
  return bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(1)} م.ب`
    : `${Math.max(1, Math.round(bytes / 1024))} ك.ب`;
}
