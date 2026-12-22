// SPDX-License-Identifier: Apache-2.0
// Exercise every bus address, arbitrary pin transitions, idle clocks,
// opposite half samples and data held across pauses in the transfer.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {createHash} = require("node:crypto");
const {spawnSync} = require("node:child_process");
const api = require("./sim.js");

const [wasm,native] = process.argv.slice(2);
const bytes = fs.readFileSync(wasm);
const compiled = new WebAssembly.Module(bytes);
const hash = b => createHash("sha256").update(b).digest("hex");
function exercise(seed,period) {
  let state=seed;
  function word() {
    state ^= state<<13;
    state ^= state>>>17;
    state ^= state<<5;
    return state>>>0;
  }
  const core=api.instantiate(compiled);
  const length=65536;
  const tape=Buffer.alloc(length*16);
  const written=new Set(),read=new Set();
  let halves=0,reads=0,writes=0;
  core.boot();
  for (let i=0; i<length; ++i) {
    const offset=16*i;
    const pins=word(), pads=pins&65535, mid=pins>>>16;
    const dice=word(), half=dice&1;
    const op=Math.floor(i/period);
    const addr=op<256 ? (op&127) : (dice>>>13)&127;
    const flags=half | (i%period ? 0 : (op<256 ? op<128 : dice&2) ? 2 : 12);
    const data=flags&2 ? word() : 0;
    const out=core.tick(pads,mid,flags,addr,data);
    tape.writeUInt16LE(pads,offset);
    tape.writeUInt16LE(mid,offset+2);
    tape[offset+4]=flags;
    tape[offset+5]=addr;
    tape.writeUInt32LE(flags&4 ? core.readback()>>>0 : data,offset+6);
    tape.writeUIntLE(out,offset+10,3);
    if(flags&4) {read.add(addr); reads++;}
    if(flags&2) {written.add(addr); writes++;}
    if(half && mid!==pads) halves++;
  }
  assert.equal(written.size,128);
  assert.equal(read.size,128);
  assert(halves>length/3);
  function run(t) {
    return spawnSync(native,[],{input:t,encoding:"utf8",timeout:180000});
  }
  const r=run(tape);
  assert.equal(r.status,0,[seed,period,r.error,r.stdout,r.stderr].join(" "));
  assert.equal(r.stdout,length+" clocks identical\n");
  const corrupted=Buffer.from(tape);
  const damage=period*130;
  corrupted[damage*16+6]^=1;
  const bad=run(corrupted);
  assert.equal(bad.status,1);
  assert(bad.stdout.startsWith("clock "+damage+": read of "),bad.stdout);
  const result={seed,period,length,reads,writes,halves,sha256:hash(tape)};
  console.error(JSON.stringify(result));
  return result;
}
const groups=[exercise(16987063,12),exercise(747819,5),exercise(329837,9),exercise(104191,16)];
console.log(JSON.stringify({sha256:hash(bytes),groups},null,2));
