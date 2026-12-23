// SPDX-License-Identifier: Apache-2.0
// Compare the stimulus generator against both-edge pin recordings.
"use strict";
const {readFileSync} = require("node:fs");
const {gunzipSync} = require("node:zlib");
const {createHash} = require("node:crypto");
const {join} = require("node:path");
const assert = require("node:assert/strict");
const S = require("./signals.js");
const [input,...folders] = process.argv.slice(2);
const plan = JSON.parse(readFileSync(input));
const jitter = plan.jitter.map(j => Buffer.from(j,"base64"));
assert.ok(folders.length);
for(const folder of folders) {
  const run = JSON.parse(readFileSync(join(folder,"run.json")));
  const cfg = plan[run.offset===93 ? "slower" : "faster"].config;
  for(const key of ["offset","armed","slots","host_cycles","device_cycles","phase"]) {
    assert.deepEqual(cfg[key], run[key]);
  }
  const {rx,details} = S.inputs(cfg,run.reports,jitter);
  const chip = gunzipSync(readFileSync(join(folder,"device.gz")));
  for(let i=0; i<rx.length; i++) {
    const actual = chip[6*(cfg.armed+(i>>1))+4+(i&1)]&64;
    if(actual!==rx[i]) throw Error("Network input differs at half-cycle "+i);
  }
  assert.equal(createHash("sha256").update(rx).digest("hex"),run.gpio6);
  console.log(folder,run.gpio6,details.map(frame=>frame.udp));
}
for(const payload of ["", "12", "X000000000000000", "00000000000000000"]) {
  assert.throws(()=>S.parse(payload));
}
assert.throws(()=>S.inputs(plan.slower.config,["E0123456789abcde","e0123456789abcde"],jitter));
assert.equal(S.hex(S.datagram(S.parse("00ff471180420f2a"),1).slice(40,42)),"ffff");
