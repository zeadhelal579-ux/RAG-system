// Computes demonstration invoice amounts in scaled integers.
export function decimalText(value: string | null): string | null {
  if (!value?.trim()) return null;
  return value
    .trim()
    .replace(/[٠-٩۰-۹]/g, (digit) => String(digit.charCodeAt(0) % 16))
    .replace(/[,٬ ]/g, "")
    .replace(/٫/g, ".")
    .replace(/^\+/, "");
}

export function scaled(value: string | null, digits: number): bigint | null {
  const normalized = decimalText(value);
  if (normalized === null || !/^\d{1,12}(\.\d{1,6})?$/.test(normalized)) return null;
  const [major = "0", minor = ""] = normalized.split(".");
  const factor = 10n ** BigInt(digits);
  const padded = minor.padEnd(digits + 1, "0");
  return (
    BigInt(major) * factor +
    BigInt(padded.slice(0, digits) || "0") +
    ((padded[digits] ?? "0") >= "5" ? 1n : 0n)
  );
}

export function printable(value: bigint, digits = 2): string {
  const divisor = 10n ** BigInt(digits);
  const absolute = value < 0n ? -value : value;
  return `${value < 0n ? "-" : ""}${absolute / divisor}.${(absolute % divisor).toString().padStart(digits, "0")}`;
}
