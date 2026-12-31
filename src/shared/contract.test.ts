// Guards the reviewed revision requirement and key V1 response shapes.
import { describe, expect, it } from "vitest";
import { errorDto, reviewDto, sourceDto } from "./api/types";
import { isProcessing } from "./contract";
import { reviewFixture } from "../test/reviewFixture";

describe("reviewed V1 contract", () => {
  it("requires the row revision returned by API-12 and API-13", () => {
    const valid = reviewFixture();
    expect(reviewDto(valid).revision).toBe(3);
    expect(() => reviewDto({ ...valid, revision: undefined })).toThrow(/revision/);
  });

  it("keeps source snapshots and rejects out-of-contract source kinds", () => {
    const source = {
      type: "purchase_order",
      id: "po-id",
      ref: "2026-0412",
      document_id: null,
      snapshot: { total: "126000.00" },
    };
    expect(sourceDto(source).snapshot.total).toBe("126000.00");
    expect(() => sourceDto({ ...source, type: "estimated" })).toThrow(/type/);
  });

  it("accepts structured conflict details and only polls active processing states", () => {
    const details = [{ current_status: "needs_review", current_revision: 4 }];
    expect(
      errorDto({ error: { code: "STATE_CONFLICT", message: "Stale", request_id: "id", details } })
        .error.details,
    ).toEqual(details);
    expect(isProcessing("uploaded")).toBe(true);
    expect(isProcessing("extracting")).toBe(true);
    expect(isProcessing("failed")).toBe(false);
  });
});
