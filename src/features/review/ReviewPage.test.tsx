// Exercises review changes against test fixtures without a running backend.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../shared/api/client";
import type { InvoiceDocument } from "../../shared/api/types";
import { ar } from "../../shared/i18n/ar";
import { reviewFixture } from "../../test/reviewFixture";
import { ReviewPage } from "./ReviewPage";
import { approveReview, getReview, saveReview } from "./api";

const navigate = vi.hoisted(() => vi.fn());
vi.mock("react-router", async (original) => ({
  ...(await original<typeof import("react-router")>()),
  useNavigate: () => navigate,
}));
vi.mock("../auth/session", () => ({ useSession: () => ({ hasPermission: () => false }) }));
vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  getReview: vi.fn(),
  saveReview: vi.fn(),
  approveReview: vi.fn(),
}));

function renderReview(): void {
  const router = createMemoryRouter(
    [
      { path: "/documents/:document_id/review", element: <ReviewPage /> },
      { path: "/", element: <p>done</p> },
    ],
    { initialEntries: ["/documents/doc-1/review"] },
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("ReviewPage", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(getReview).mockResolvedValue(reviewFixture());
  });

  it("saves the corrected invoice before approving the updated revision", async () => {
    const approved: InvoiceDocument = {
      id: "doc-1",
      filename: "test.png",
      status: "approved",
      type: "purchase_invoice",
      purchase_order_id: "po-1",
      flags_summary: null,
      failure_code: null,
      uploaded_by: { id: "user", display_name: "Test" },
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    };
    vi.mocked(saveReview).mockResolvedValue(
      reviewFixture({ revision: 4, total: "72500.00", blocking: false }),
    );
    vi.mocked(approveReview).mockResolvedValue({
      document: approved,
      purchase_order: {
        source_document_id: "doc-1",
        id: "po-1",
        po_number: "2026-0448",
        currency: "EGP",
        date: "2026-11-18",
        supplier: { id: "supplier-1", name: "أحمد حسن" },
        tax_amount: null,
        discount_amount: null,
        total: "72500.00",
        paid: "40000.00",
        remaining: "32500.00",
        items: [],
      },
    });
    renderReview();
    const total = await screen.findByLabelText(ar.review.field.total_amount);
    expect(screen.getByRole("button", { name: ar.review.approve })).toBeDisabled();
    fireEvent.change(total, { target: { value: "72500.00" } });
    fireEvent.blur(total);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: ar.review.approve })).toBeEnabled(),
    );
    expect(saveReview).toHaveBeenCalledWith(
      "doc-1",
      expect.objectContaining({
        expected_revision: 3,
        header: expect.objectContaining({ total_amount: "72500.00" }),
      }),
      expect.any(AbortSignal),
    );
    fireEvent.click(screen.getByRole("button", { name: ar.review.approve }));
    fireEvent.click(await screen.findByRole("button", { name: ar.review.confirmApprove }));
    await waitFor(() =>
      expect(approveReview).toHaveBeenCalledWith(
        "doc-1",
        { expected_revision: 4, acknowledge: [] },
        expect.any(AbortSignal),
      ),
    );
    await waitFor(() =>
      expect(navigate).toHaveBeenCalledWith("/", { state: { flash: "approved" } }),
    );
    expect(screen.getByText(ar.review.readOnly)).toBeVisible();
  });

  it("keeps local edits when another reviewer saves a newer revision", async () => {
    vi.mocked(getReview)
      .mockResolvedValueOnce(reviewFixture())
      .mockResolvedValue(reviewFixture({ revision: 4, total: "72510.00" }));
    vi.mocked(saveReview).mockRejectedValueOnce(new ApiError("STATE_CONFLICT", 409));
    renderReview();
    const total = await screen.findByLabelText(ar.review.field.total_amount);
    fireEvent.change(total, { target: { value: "72501.00" } });
    fireEvent.blur(total);
    const conflict = await screen.findByRole("region", { name: ar.review.comparison });
    expect(conflict).toHaveTextContent("72510.00");
    expect(conflict).toHaveTextContent("72501.00");
    expect(total).toHaveValue("72501.00");
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: ar.review.discard }));
    });
    expect(total).toHaveValue("72510.00");
  });
});
