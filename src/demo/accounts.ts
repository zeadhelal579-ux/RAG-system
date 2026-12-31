// Defines public, fictional identities for the isolated browser demo.
import type { Identity } from "../shared/api/types";
import { PERMISSIONS } from "../shared/contract";

export const demoCompanies = {
  copper: { id: "10000000-0000-4000-8000-000000000001", name: "النحاس للتوريدات", currency: "EGP" },
  nile: { id: "10000000-0000-4000-8000-000000000002", name: "النيل للصناعات", currency: "EGP" },
} as const;

export const demoAccounts = {
  owner: {
    tenant: demoCompanies.copper,
    user: {
      id: "20000000-0000-4000-8000-000000000001",
      display_name: "مريم عادل",
      role: "manager",
      email: "owner@copper.demo",
      permissions: [...PERMISSIONS],
    },
  },
  reviewer: {
    tenant: demoCompanies.copper,
    user: {
      id: "20000000-0000-4000-8000-000000000002",
      display_name: "سارة حسن",
      role: "reviewer",
      email: "reviewer@copper.demo",
      permissions: ["view_documents", "upload_documents", "review_extractions"],
    },
  },
  limited: {
    tenant: demoCompanies.copper,
    user: {
      id: "20000000-0000-4000-8000-000000000003",
      display_name: "علي سالم",
      role: "limited",
      email: "limited@copper.demo",
      permissions: ["ask_data"],
    },
  },
  other: {
    tenant: demoCompanies.nile,
    user: {
      id: "20000000-0000-4000-8000-000000000004",
      display_name: "هنا محمود",
      role: "manager",
      email: "owner@nile.demo",
      permissions: [...PERMISSIONS],
    },
  },
} satisfies Record<string, Identity>;
