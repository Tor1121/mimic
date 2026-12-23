// SPDX-License-Identifier: Apache-2.0
// Connect two full packages. Supply new data only after reset and SPI setup.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const L = require("./line.js"), P = require("./chips.js"), R = require("./receive.js");
const S = require("./setup.cjs");
const model = fs.readFileSync(process.argv[2]), rx = fs.readFileSync(process.argv[3]);
const input = JSON.parse(rx);
const plan = {...S.transmitters(),...input};
assert.deepEqual(Object.keys(input).sort(),["rx","service"]);
R.program(plan.service);
const result = {module:S.hash(model),setup:S.hash(rx),trials:{}};
for (const name of ["clean","changed"]) {
  const {info,receipt} = S.original(name);
  const pair = P.boot(model,plan,info.changed);
  const boot = P.responses(pair.rxTape,plan.rx.commands);
  const steps = [], t = [pair.txTape], r = [pair.rxTape], wires = [];
  console.error(name,"armed",plan.tx.start,plan.rx.start);
  for (const message of info.frames) {
    const body = L.unhex(message);
    const {tx,wave,wire,rx,replies} = P.send(pair,L.encode(body[0],L.unpack(body)));
    const fifo = R.decode(replies);
    R.compare(wire,fifo);
    assert.equal(fifo.accepted,!info.changed);
    assert.equal(fifo.body,info.changed ? "fedcba9876543210".repeat(2) : message);
    assert.equal(fifo.crc,L.checksum(body));
    steps.push({message,tx:S.hash(tx),rx:S.hash(rx),pulse:S.hash(wave),
                symbols:wire.marks.length,stuff:wire.inserted,replies,fifo});
    t.push(tx);
    r.push(rx);
    wires.push(wave);
    console.error(name,body[0],"received",fifo.id,"irq",fifo.irq,"residue",L.word(fifo.residue));
  }
  const pins = S.hash(Buffer.concat(t)), pulse = S.hash(Buffer.concat(wires));
  assert.equal(pins,receipt.pins);
  assert.equal(pulse,receipt.pulse);
  result.trials[name] = {tx:pins,rx:S.hash(Buffer.concat(r)),pulse,
    txStart:S.hash(pair.txTape),rxStart:S.hash(pair.rxTape),
    rxClocks:plan.rx.start+L.period*steps.length,txClocks:receipt.cycles,boot,steps};
}
console.log(JSON.stringify(result,null,2));
