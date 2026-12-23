// SPDX-License-Identifier: Apache-2.0
// Compare every original clock, from release of reset through three input slots.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const S = require("./setup.cjs"), L = require("./line.js"), P = require("./chips.js");
const plan = S.transmitters();
const model = fs.readFileSync(process.argv[2]);
const results = {module:S.hash(model),runs:{}};
function compare(a,b) {
  assert.equal(a.length,b.length);
  for(let i=0;i<a.length;i++) {
    if (a[i]!==b[i]) throw new Error("Clock "+Math.floor(i/5)+", lane "+(i%5)+" got "+a[i]+" wanted "+b[i]);
  }
}
for (const name of ["clean","changed"]) {
  const {tape,info,receipt} = S.original(name);
  const circuit = P.boot(model,plan,info.changed);
  compare(circuit.txTape,tape.subarray(0,5*info.start));
  const selected = info.changed ? plan.altered : plan.tx;
  assert.deepEqual(P.responses(circuit.txTape,selected.commands),info.commands.map(c=>c[2]));
  const record = [circuit.txTape], samples = [], pulses = [];
  for (const [i,source] of info.frames.entries()) {
    const data = L.unhex(source), target = receipt.frames[i];
    assert.deepEqual(L.encode(data[0],L.unpack(data)),data);
    const {tx,wave,wire} = P.send(circuit,data);
    const offset = 5*(info.start+i*L.period);
    compare(tx,tape.subarray(offset,offset+tx.length));
    assert.equal(wire.body,target.body);
    assert.equal(wire.id,target.model);
    assert.deepEqual(wire.channels,target.channels);
    assert.equal(wire.crc,parseInt(target.check,16));
    assert.equal(wire.expected,parseInt(target.calculated,16));
    assert.deepEqual(wire.inserted,target.inserted);
    assert.equal(wire.marks.length,target.pulses);
    assert.equal(wire.end,target.end);
    assert.equal(wire.crc,L.checksum(data));
    record.push(tx);
    samples.push(wave);
    pulses.push(wire.marks.length);
    console.error(name,"model",data[0],wire.marks.length,"pulses");
  }
  const pins = S.hash(Buffer.concat(record)), pulse = S.hash(Buffer.concat(samples));
  assert.equal(pins,receipt.pins);
  assert.equal(pulse,receipt.pulse);
  results.runs[name] = {clocks:tape.length/5,commands:selected.commands.length,pins,pulse,pulses};
}
console.log(JSON.stringify(results,null,2));
