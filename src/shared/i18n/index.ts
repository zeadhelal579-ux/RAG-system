// Interpolates named variables into the Arabic interface dictionary.
export function interpolate(
  template: string,
  values: Readonly<Record<string, string | number>>,
): string {
  return template.replace(/\{([a-zA-Z]+)\}/g, (match, name: string) =>
    String(values[name] ?? match),
  );
}
