// Decodes untrusted JSON before it reaches React or domain code.
export type Decoder<T> = (value: unknown, path?: string) => T;
export type Decoded<T> = T extends Decoder<infer Result> ? Result : never;

export function invalid(path: string): never {
  throw new TypeError(`Invalid API payload at ${path}`);
}

export const text: Decoder<string> = (value, path = "$") =>
  typeof value === "string" ? value : invalid(path);
export const boolean: Decoder<boolean> = (value, path = "$") =>
  typeof value === "boolean" ? value : invalid(path);
export const integer: Decoder<number> = (value, path = "$") =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : invalid(path);
export const record: Decoder<Record<string, unknown>> = (value, path = "$") =>
  typeof value === "object" && value !== null && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value))
    : invalid(path);
export const unknownValue: Decoder<unknown> = (value) => value;

export function literal<const T extends readonly string[]>(...values: T): Decoder<T[number]> {
  return (value, path = "$") => values.find((item) => item === value) ?? invalid(path);
}

export function nullable<T>(decode: Decoder<T>): Decoder<T | null> {
  return (value, path) => (value === null ? null : decode(value, path));
}

export function optional<T>(decode: Decoder<T>): Decoder<T | undefined> {
  return (value, path) => (value === undefined ? undefined : decode(value, path));
}

export function array<T>(decode: Decoder<T>): Decoder<T[]> {
  return (value, path = "$") => {
    if (!Array.isArray(value)) return invalid(path);
    return value.map((item: unknown, index) => decode(item, `${path}[${index}]`));
  };
}

type Shape = Record<string, Decoder<unknown>>;
type DecodedShape<T extends Shape> = { [K in keyof T]: Decoded<T[K]> };

export function object<T extends Shape>(shape: T): Decoder<DecodedShape<T>> {
  return (value, path = "$") => {
    const input = record(value, path);
    const entries = Object.entries(shape).map(([key, decode]) => [
      key,
      decode(input[key], `${path}.${key}`),
    ]);
    // Every output property comes from the decoder at its matching schema key.
    return Object.fromEntries(entries) as DecodedShape<T>;
  };
}

export function fields<const K extends string, T>(
  keys: readonly K[],
  decode: Decoder<T>,
): Decoder<Record<K, T>> {
  // The entries preserve the exact key union and share the same decoder.
  return object(
    Object.fromEntries(keys.map((key) => [key, decode])) as Record<K, Decoder<T>>,
  ) as Decoder<Record<K, T>>;
}
