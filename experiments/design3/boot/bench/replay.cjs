// SPDX-License-Identifier: Apache-2.0
// Compare the portable package to a Verilog run with the same external inputs.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {gunzipSync} = require("node:zlib");
const {createHash} = require("node:crypto");
const {join} = require("node:path");
const hash = data => createHash("sha256").update(data).digest("hex");
const [model, folder, limit] = process.argv.slice(2);
const manifest = JSON.parse(fs.readFileSync(join(folder,"run.json")));
const wasm = fs.readFileSync(model);
const circuit = new WebAssembly.Module(wasm);
assert.deepEqual(WebAssembly.Module.imports(circuit),[]);
const results = {module:hash(wasm), sides:{}};
for(const side of ["host","device"]){
  const tape = gunzipSync(fs.readFileSync(join(folder,side+".gz")));
  assert.equal(hash(tape), manifest[side]);
  assert.equal(tape.length, 6*manifest[side+"_cycles"]);
  const rtl = new WebAssembly.Instance(circuit).exports;
  const count = Math.min(limit ? Number(limit) : Infinity, tape.length/6);
  assert.ok(Number.isSafeInteger(count) && count>0);
  const out = Buffer.alloc(count*3);
  let last = rtl.boot();
  for(let i=0,k=0;i<count;i++,k+=6){
    const next = rtl.pulse(tape[k],tape[k+4],tape[k+5]);
    const actual = rtl.previous();
    const expected = tape[k+1] | (tape[k+2]<<8) | (tape[k+3]<<16);
    if(actual!==expected || ((actual^last)&0xffff00)){
      throw new Error(JSON.stringify({side,clock:i,expected,actual,last,next,inputs:[tape[k],tape[k+4],tape[k+5]]}));
    }
    out[3*i] = actual;
    out[3*i+1] = actual>>8;
    out[3*i+2] = actual>>16;
    last = next;
  }
  results.sides[side] = {tape:hash(tape),clocks:count,outputs:hash(out)};
}
console.log(JSON.stringify(results,null,2));
