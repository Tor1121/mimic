// SPDX-License-Identifier: Apache-2.0
// Compare package readout, two fresh compiled cores and native simulators.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const {spawnSync} = require("node:child_process");
const {inflateSync} = require("node:zlib");
const {createHash} = require("node:crypto");

const lab = require("../live/sim.js");
const scope = require("./live.js");
const source = process.env.SCOPE_IMAGE || path.join(__dirname, "../live/image.json");
const image = JSON.parse(fs.readFileSync(source));
const unpack = value => inflateSync(Buffer.from(value,"base64"));
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const wasm = unpack(image.model);
assert.equal(hash(wasm), image.sha256);
const mod = new WebAssembly.Module(wasm);
const fresh = () => lab.instantiate(mod);
const setup = {};
for (const [key, item] of Object.entries(require("./setup.json"))) {
  const raw = unpack(item.data);
  assert.equal(hash(raw), item.sha256);
  assert.equal(raw.length, 16*item.clocks);
  setup[key] = raw;
}
const native = process.argv.slice(2);
const captures = [];
let clocks=0, controls=0, reference;
function replay(tape, initial, count) {
  const data = Buffer.from(tape);
  assert.deepEqual(data.subarray(0,initial.length), initial);
  // No host transfer during the hold-off, exchange or self-triggered stop.
  for (let i=initial.length;i<initial.length+count*16;i+=16) assert.equal(data[i+4],0);
  for (const binary of native) {
    const p=spawnSync(binary, [], {input:data,encoding:"utf8"});
    assert.equal(p.status,0, String(p.error || p.stderr || p.stdout));
    assert.equal(p.stdout, data.length/16+" clocks identical\n");
  }
  clocks+=data.length/16;
  return hash(data);
}
function run(width, message, delay, fault, expected, file) {
  const input={width,message,delay,fault};
  const result=scope.run(lab,fresh,setup,input);
  const {net,raw,usb,start,cursor,overlap,changed}=result;
  assert.equal(usb.bytes,message);
  assert.equal(raw.length,width===4 ? 4096 : 5120);
  assert.equal(start+usb.token.k,7);
  assert.ok(overlap>0 && overlap<=72);
  assert.equal(changed.length,{clean:0,negative:1,coherent:5}[fault]);
  const pair=fault==="negative" && width===4, flip=fault==="coherent";
  assert.equal(net.problem,pair?"pair":flip?"fcs":null);
  assert.equal(net.fcs,!flip);
  assert.equal(net.checksum,!flip);
  assert.equal(net.differential,pair?changed[0]:-1);
  const sent=Buffer.from(message,"hex");
  if (flip) sent[0]^=1;
  assert.equal(net.report,sent.toString("hex"));
  if (expected) {
    assert.equal(delay,expected.holdoff);
    assert.equal(hash(raw),expected.recording);
    assert.equal(cursor,expected.cursor);
    assert.equal(start,expected.history_start);
    if(file) assert.deepEqual(Buffer.from(raw),fs.readFileSync(path.join(__dirname,file)));
    if (expected.changed) {
      assert.deepEqual([changed[0]+start,changed.at(-1)+1+start],expected.changed);
    } else {
      const record=expected.result;
      assert.equal(overlap,record.simultaneous_clocks);
      for(const key of ["token","data","ack"])
        assert.deepEqual([usb[key].k,usb[key].stop],record.usb[key]);
      assert.deepEqual([net.start,net.stop],record.ethernet.frame);
      assert.deepEqual([net.stop,net.release],record.ethernet.pulse);
      assert.equal(net.check,record.ethernet.fcs);
      assert.equal(net.report,record.ethernet.report);
    }
  }
  const duration=delay+14+4032;
  const sender=replay(result.sender,setup.sender,duration);
  const recorder=replay(result.recorder,width===4?setup.four:setup.three,duration);
  captures.push({...input,cursor,start,overlap,sender,recorder,recording:hash(raw)});
  return result;
}
const four=require("./four.json"), three=require("./pair.json");
const report="7fc3ff018000a601";
for (const [width, fault, row, file] of [
  [4,"clean",four.clean,"both.raw"],[4,"negative",four.negative,"negative.raw"],
  [4,"coherent",four.coherent,"coherent.raw"],[3,"clean",three.clean,"one.raw"],
  [3,"negative",three.clean,"one.raw"],[3,"coherent",three.flipped]
]) {
  const test=run(width,report,17123,fault,row,file);
  if (!reference) reference=test;
  assert.deepEqual(test.sender,reference.sender);
}
assert.equal(captures[3].recorder,captures[4].recorder);
assert.notEqual(captures[0].recorder,captures[1].recorder);
// Vary both Manchester and stuffing phase. Include both delay limits.
for (const [message,delay,fault] of [
  ["0000000000000000",5160,"clean"], ["ffffffffffffffff",5161,"coherent"],
  ["010fffffff000ba0",7109,"negative"],["02b70170e97c990e",65535,"clean"],
  ["f0e1d2c3b4a59687",19363,"clean"]
]) {
  const left=run(3,message,delay,fault);
  const right=run(4,message,delay,fault);
  assert.deepEqual(left.sender,right.sender);
  assert.equal(left.overlap,right.overlap);
  assert.equal(left.net.report,right.net.report);
  assert.equal(left.net.check,right.net.check);
}
function reject(f) {assert.throws(f); controls++;}
for (const change of [{width:2},{message:"1100"},{message:"1".repeat(15)+"m"},
                     {fault:"open"},{delay:5159},{delay:65536},{delay:6000.5}])
  reject(()=>scope.run(lab,fresh,setup,{message:report,width:4,delay:7200,fault:"clean",...change}));
const {raw,usb,net}=reference;
reject(()=>scope.decode(lab.probes,raw.slice(1)));
for (const [i,mask] of [[0,16],[usb.token.k+8,1],[usb.data.k+66,3],[usb.ack.k+10,2],
                        [net.start+3,4],[net.stop+4,12]]) {
  const broken=raw.slice();
  broken[i]^=mask;
  reject(()=>scope.decode(lab.probes,broken));
}
assert.equal(new Set(Array.from({length:1024},(_,i)=>scope.physical(i))).size,1024);
console.log(JSON.stringify({variant:image.variant,clocks_per_native:clocks,controls,captures},null,2));
