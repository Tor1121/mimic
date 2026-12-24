// SPDX-License-Identifier: Apache-2.0
// The initial view is a separate decoded capture. It is never sent to the worker.
"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {gunzipSync} = require("node:zlib");
const S = require("./signals.js");
const clock = require("./clock.js");
const reader = require("./decode.js");
const folder = join(__dirname,"../clocks/evidence/slower-5ns");
const read = name => JSON.parse(readFileSync(join(folder,name+".json")));
const run = read("run"), timing = read("timing");
const setup = JSON.parse(readFileSync(0,"utf8"));
(async()=>{
  const {config:cfg,prefix} = setup.slower;
  const waves = S.inputs(cfg,run.reports,setup.jitter.map(clock.unpack));
  waves.hidden = timing.missing.map(t=>(t+1000000)/2000000);
  for(const name of ["host","device"]) {
    const count = name==="host" ? cfg.host_cut : cfg.armed;
    const data = gunzipSync(readFileSync(join(folder,name+".gz")));
    assert.equal(await clock.digest(data),run[name]);
    assert.equal(await clock.digest(data.subarray(0,6*count)),prefix[5000][name]);
    waves[name] = data;
  }
  assert.equal(await clock.digest(waves.rx),run.gpio6);
  const result = reader.inspect(waves,cfg,run.reports,true,5000);
  assert.deepEqual(result.inputs.map(p=>p.raw),timing.receive.map(p=>p.raw));
  assert.deepEqual(result.frames.map(p=>p.fcs),timing.send.map(p=>p.fcs));
  assert.equal(result.packets.length,timing.packets);
  console.log(JSON.stringify({mode:"slower",ps:5000,loss:true,recorded:true,reports:run.reports,
    hashes:{host:run.host,device:run.device},result}));
})().catch(e=>{console.error(e);process.exitCode=1;});
