/** `initiative-plugin-sdk uid`: a uid the contract takes, new each time. */

import { expect, it } from "vitest";

import { CAPS, CHARSETS } from "../src/contract.js";
import { mintUid } from "../src/uid.js";

it("mints a uid of the contract's length and characters, never the same one", () => {
  const uid = mintUid();
  expect(uid).toHaveLength(CAPS.uidLength);
  expect([...uid].every((char) => CHARSETS.uid.includes(char))).toBe(true);
  expect(mintUid()).not.toBe(uid);
});
