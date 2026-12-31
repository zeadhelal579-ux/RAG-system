// Verifies lossless financial formatting and the display timezone contract.
import { describe, expect, it } from "vitest";
import { formatDate, formatDecimal, formatMoney } from "./format";

describe("formatting", () => {
  it("keeps money and large values exact", () => {
    expect(formatMoney("126000.00")).toBe("126,000.00 ج.م");
    expect(formatDecimal("-12345678911121314.500")).toBe("-12,345,678,911,121,314.5");
    expect(formatDecimal("0.000")).toBe("0");
  });

  it("preserves invoice dates and converts timestamps for Cairo", () => {
    expect(formatDate("2026-11-03")).toContain("3");
    expect(formatDate("2026-11-03T22:00:00.000Z")).toEqual(formatDate("2026-11-04"));
    expect(formatDate("invalid date")).toBe("invalid date");
  });
});
