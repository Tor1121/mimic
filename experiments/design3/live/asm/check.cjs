// SPDX-License-Identifier: Apache-2.0
"use strict";

// The same static smoke check runs with and without CommonJS globals.
const api = typeof module === "undefined" ? labAsm : require("./assembler.js");
const smoke = api.assemble(".program hello\n.side_set 1 opt pindirs\na: set x, 1 side 1 [2]\njmp x--, a");
if (smoke.words.join() !== [0xfa21, 0x0040].join() || smoke.sideCount !== 1 ||
    !smoke.sideOptional || !smoke.sidePindirs || smoke.wrapTarget || smoke.wrap !== 1)
  throw new Error("side-set smoke check failed");

function check(source) {
  let p;
  try {
    p = api.assemble(source);
  } catch (error) {
    if (!(error instanceof Error) || !Number.isInteger(error.line) || error.line < 1 ||
        !error.message.startsWith("line " + error.line + ": ")) throw error;
    return {line: error.line, message: error.message};
  }
  if (Object.keys(p).sort().join() !== "name,sideCount,sideOptional,sidePindirs,words,wrap,wrapTarget" ||
      typeof p.name !== "string" || typeof p.sidePindirs !== "boolean" ||
      typeof p.sideOptional !== "boolean" || !Number.isInteger(p.sideCount) ||
      p.sideCount < 0 || p.sideCount + Number(p.sideOptional) > 5 ||
      !Array.isArray(p.words) || p.words.length < 1 || p.words.length > 32 ||
      !p.words.every(n => Number.isInteger(n) && n >= 0 && n <= 65535) ||
      ![p.wrap, p.wrapTarget].every(n => Number.isInteger(n) && n >= 0 && n < p.words.length))
    throw new Error("invalid result for " + JSON.stringify(source));
  return p;
}

if (typeof module !== "undefined") {
  const cases = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
  process.stdout.write(JSON.stringify(cases.map(check)));
}
