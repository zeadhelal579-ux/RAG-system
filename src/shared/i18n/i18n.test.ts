// Ensures every status, API error, permission, flag and chat phase has Arabic copy.
import { expect, it } from "vitest";
import {
  CHAT_PHASES,
  DOCUMENT_STATUSES,
  ERROR_CODES,
  FAILURE_CODES,
  FLAG_SEVERITY,
  PERMISSIONS,
  ROLES,
  SOURCE_TYPES,
} from "../contract";
import { ar } from "./ar";

it("covers all user-facing names from the V1 contract", () => {
  const groups = [
    [Object.keys(ar.status), DOCUMENT_STATUSES],
    [Object.keys(ar.errors), [...ERROR_CODES, ...FAILURE_CODES]],
    [Object.keys(ar.permissions), PERMISSIONS],
    [Object.keys(ar.flags), Object.keys(FLAG_SEVERITY)],
    [Object.keys(ar.sources), SOURCE_TYPES],
    [Object.keys(ar.chat.status), CHAT_PHASES],
    [Object.keys(ar.roles), ROLES],
  ] as const;
  for (const [translated, contract] of groups)
    expect(translated).toEqual(expect.arrayContaining([...contract]));
});
