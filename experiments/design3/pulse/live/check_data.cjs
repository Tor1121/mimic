// SPDX-License-Identifier: Apache-2.0
// Read the archived package pins. No PIO code, circuit or host library here.
"use strict";
const assert = require("node:assert/strict");
const L = require("./line.js"), C = require("./chips.js"), R = require("./receive.js");
const S = require("./setup.cjs");

function read(mode) {
  const {info,receipt,tape} = S.original(mode);
  const program = info.commands.map(([start,bytes])=>[start,8,bytes]);
  const requests = C.clocks(program,info.start);
  for(let i=0;i<requests.length;i++) assert.equal(tape[i*5],requests[i]);
  assert.deepEqual(C.responses(tape,program),info.commands.map(r=>r[2]));
  assert.throws(()=>C.clocks(program,info.disconnected-1),/past end/);
  assert.throws(()=>C.clocks([program[0],program[0]],info.start),/schedule/);
  const damaged = Buffer.from(tape.subarray(0,info.start*5));
  damaged[(program[0][0]+4)*5] ^= 2;
  assert.throws(()=>C.responses(damaged,program),/Missing SPI edge/);
  const waves = [];
  for (const [i,request] of info.frames.entries()) {
    const entry = receipt.frames[i];
    const first = 5*(info.start+L.period*i);
    const body = L.unhex(request);
    assert.equal(L.hex(L.encode(body[0],L.unpack(body))),request);
    const waveform = new Uint8Array(L.period), input = L.strobe(body);
    for (let j=0;j<L.period;j++) {
      const pin = tape[first+5*j+2];
      waveform[j] = pin>>5&1;
      assert.equal(pin&31,j<2048 ? input[j] : 0);
    }
    const wire = L.parse(waveform);
    assert.equal(wire.marks[0].low,entry.first);
    assert.equal(wire.end,entry.end);
    assert.equal(wire.marks.length,entry.pulses);
    assert.deepEqual(wire.inserted,entry.inserted);
    assert.equal(wire.body,entry.body);
    assert.deepEqual(wire.channels,entry.channels);
    assert.equal(wire.id,entry.model);
    assert.equal(wire.crc,L.checksum(body));
    assert.equal(L.word(wire.crc),entry.check.toUpperCase());
    assert.equal(L.word(wire.expected),entry.calculated.toUpperCase());
    assert.equal(wire.crc===wire.expected,entry.valid);
    waves.push(waveform);
  }
  assert.equal(S.hash(Buffer.concat(waves)),receipt.pulse);
  console.log(mode,info.frames.length,"slots",receipt.cycles,"clocks",receipt.pulse);
  return waves;
}

function edges(samples) {
  assert.throws(()=>L.parse(samples.subarray(1)),/clock count/);
  const wire = L.parse(samples), marks = wire.marks;
  assert.deepEqual(wire.inserted,[15,153]);
  function eight(offset) {
    return marks.slice(offset,offset+8).reduce((n,m)=>n*2+m.bit,0);
  }
  assert.equal(eight(153),0x3f);
  assert.equal(eight(154),0x7e);
  // The first falling edge in a package slot is 18 clocks later
  // than in the stand-alone core capture. Check both coordinates.
  const core = require("node:zlib").gunzipSync(
    require("node:fs").readFileSync(require("node:path").join(__dirname,"../tx/evidence/core/62.bin.gz"))
  );
  assert.equal(core.indexOf(0),2240);
  assert.equal(marks[0].low,2258);
  assert.equal(marks[153].low,132050);
  assert.equal(marks[154].low,132818);
  assert.deepEqual(Buffer.from(samples.subarray(marks[153].low,marks[154].low+768)),
                   core.subarray(132032,132800+768));
  for (const i of [0,15,153,161]) {
    const altered = samples.slice();
    altered[marks[i].high] = 0;
    assert.throws(()=>L.parse(altered),/Low interval/);
  }
  const last = samples.slice();
  last.copyWithin(marks[153].low,marks[154].low);
  assert.throws(()=>L.parse(last),/missing final zero/);
  function widen(i) {
    const copy = samples.slice(), end = marks[i].high;
    assert.equal(marks[i].bit,0);
    copy.copyWithin(end+384,end);
    copy.fill(0,end,end+384);
    return copy;
  }
  for (const i of [0,154,161]) assert.throws(()=>L.parse(widen(i)),/Incorrect flag/);
  for (const i of [15,153]) assert.throws(()=>L.parse(widen(i)),/Stuffed zero missing/);
}

function inspectReplies(record) {
  let count = 0;
  for (const {steps} of Object.values(record.trials)) {
    for (const step of steps) {
      const {replies,fifo} = step;
      assert.deepEqual(R.decode(replies),fifo);
      assert.throws(()=>R.decode(replies.slice(0,-1)),/Missing readback/);
      const wire = {body:fifo.body,crc:fifo.crc,expected:L.checksum(L.unhex(fifo.body))};
      R.compare(wire,fifo);
      for(let i=0;i<12;i++) {
        const changed = replies.slice();
        // Change one real MISO bit, keeping all command bytes the same.
        const bytes = L.unhex(changed[i]);
        bytes[i===5 ? 3 : 1] ^= 1;
        changed[i] = L.hex(bytes);
        assert.throws(()=>R.compare(wire,R.decode(changed)),
                      /still running|IRQ|received words|disagree/);
        count++;
      }
    }
  }
  assert.equal(count,72);
  console.log("Detected all",count,"single-bit errors in the twelve read words");
}

const center = Array(8).fill(1024);
for(const id of [0,64,-1,1.5,"1"]) assert.throws(()=>L.encode(id,center),/model ID/);
for(const v of [0,2047,3.5,"1"]) assert.throws(()=>L.encode(1,[v,...center.slice(1)]),/Channels/);
assert.throws(()=>L.encode(1,center.slice(1)),/Channels/);
assert.throws(()=>L.unhex("f"),/hexadecimal/);
assert.throws(()=>L.unhex("0z"),/hexadecimal/);
edges(read("clean")[2]);
read("changed");
if(process.argv.includes("--series")) read("series");
if(process.argv.includes("--both")) inspectReplies(require("./evidence/pair.json"));
console.log("Pulse reader and serial controls passed");
