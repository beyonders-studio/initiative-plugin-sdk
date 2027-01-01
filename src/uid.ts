/** `initiative-plugin-sdk uid`: a catalog uid for a new plug-in. */

import { randomInt } from "node:crypto";

import { CAPS, CHARSETS } from "./contract.js";

/** A fresh catalog uid, in Crockford base32. Mint once, write it into the plug-in, never change it. */
export function mintUid(): string {
  let uid = "";
  for (let index = 0; index < CAPS.uidLength; index += 1) uid += CHARSETS.uid[randomInt(CHARSETS.uid.length)];
  return uid;
}
