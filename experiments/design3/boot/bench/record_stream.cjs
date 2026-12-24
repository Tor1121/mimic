// SPDX-License-Identifier: Apache-2.0
// Build a second example by decoding the continuous recording. Neither
// the example nor the pin history enters the cold-start worker.
"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {gunzipSync} = require("node:zlib");
const S = require("./signals.js");
const clock = require("./clock.js");
const reader = require("./decode.js");
const folder = join(__dirname,"../stream/evidence/slower-5ns");
const read = name => JSON.parse(readFileSync(join(folder,name+".json")));
const pins = name => gunzipSync(readFileSync(join(folder,name+".gz")));
const run = read("run"), rest = read("continuation"), ref = read("continuous");
const setup = JSON.parse(readFileSync(0,"utf8"));

(async()=>{
  const {config:cfg,prefix} = setup.slower;
  const groups = [], jitter = setup.jitter.map(clock.unpack);
  const mask = ref.acks.filter(a=>a.hidden);
  assert.equal(mask.length,1);
  let window;
  for (const [i,row] of [run,...rest.following].entries()) {
    window = clock.windowFor(cfg,i);
    for(const key of ["slots","armed","host_cycles","device_cycles"]) assert.deepEqual(row[key],window[key]);
    const {rx,details} = S.inputs(window,row.reports,jitter);
    assert.equal(await clock.digest(rx),row.gpio6);
    const missing = mask.find(a=>a.sof===20+7*i);
    assert.equal(Boolean(missing),row.lost_ack);
    groups.push({reports:row.reports,loss:row.lost_ack,details,hidden:missing?[missing.k-1,missing.end]:null});
  }
  const waves = {groups};
  for(const name of ["host","device"]) {
    const count = name==="host" ? cfg.host_cut : cfg.armed;
    const data = Buffer.concat([pins(name),pins("extra-"+name)]);
    assert.equal(await clock.digest(data),ref.hashes[name]);
    assert.equal(await clock.digest(data.subarray(0,6*count)),prefix[5000][name]);
    waves[name] = data;
  }
  const last = groups.at(-1);
  const result = reader.inspect(waves,window,last.reports,last.loss,5000);
  const reports = groups.flatMap(g=>g.reports);
  assert.equal(result.packets.length,ref.packets);
  assert.equal(result.polls.length,21);
  assert.deepEqual(result.inputs.map(p=>p.raw),ref.incoming.flat().map(p=>p.raw));
  assert.deepEqual(result.frames.map(p=>[p.report,p.start,p.end,p.fcs]),ref.send.map(p=>[p.report,...p.tx,p.fcs]));
  assert.deepEqual(result.polls.filter(p=>p.dropped).map(p=>p.sof),[27]);
  assert.deepEqual(result.polls.filter(p=>p.retry).map(p=>p.sof),[28]);
  assert.equal(reports[1],reports[2]);
  console.log(JSON.stringify({mode:"slower",ps:5000,loss:true,recorded:true,reports,
    hashes:ref.hashes,counts:{host:ref.host,device:ref.device},result}));
})().catch(e=>{ console.error(e); process.exitCode=1; });
