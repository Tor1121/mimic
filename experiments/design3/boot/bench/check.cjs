// SPDX-License-Identifier: Apache-2.0
// Inspect recorded captures, or reproduce each from just the clocks, serial
// inputs and new network frames. Decoding is independent of execution.
"use strict";
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {gunzipSync} = require("node:zlib");
const assert = require("node:assert/strict");
const clock = require("./clock.js");
const reader = require("./decode.js");
const S = require("./signals.js");
const [input,file,...folders] = process.argv.slice(2);
const plan = JSON.parse(readFileSync(input));
const wasm = file==="--inspect" ? null : readFileSync(file);
const jitter = plan.jitter.map(clock.unpack);
function checkPins(actual, expected, side) {
  assert.equal(actual.length,expected.length);
  for(let i=0; i<actual.length; i++) {
    if(actual[i]!==expected[i]) {
      const k = Math.floor(i/6);
      throw Error(JSON.stringify({side,k,expected:Array.from(expected.subarray(k*6,k*6+6)),
        actual:Array.from(actual.subarray(k*6,k*6+6))}));
    }
  }
}
async function one(folder) {
  const read = name => JSON.parse(readFileSync(join(folder,name+".json")));
  const run = read("run"), timing = read("timing");
  const mode = run.offset===93 ? "slower" : "faster", cfg = plan[mode].config;
  const ps = run.delay_ps||0;
  const pins = {};
  for(const side of ["host","device"]) {
    pins[side] = gunzipSync(readFileSync(join(folder,side+".gz")));
    assert.equal(await clock.digest(pins[side]),run[side]);
    assert.equal(run[side+"_cycles"],cfg[side+"_cycles"]);
  }
  let wave;
  if (wasm) {
    const system = await clock.start(wasm,plan,mode,ps);
    wave = system.run(run.reports,run.lost_ack);
    assert.throws(()=>system.run(run.reports,run.lost_ack),/Reset/);
    for(const name of ["host","device"]) checkPins(wave[name],pins[name],name);
  } else {
    const hidden = run.lost_ack ? timing.missing.map(t=>(t+1000000)/2000000) : null;
    wave = {...pins,hidden,...S.inputs(cfg,run.reports,jitter)};
  }
  assert.equal(await clock.digest(wave.rx),run.gpio6);
  const result = reader.inspect(wave,cfg,run.reports,run.lost_ack,ps);
  assert.equal(result.packets.length,timing.packets);
  assert.deepEqual(result.inputs.map(x=>x.raw),timing.receive.map(x=>x.raw));
  assert.equal(result.zero,timing.origin);
  const gaps = timing.local_gaps||timing.turnaround_ticks;
  assert.deepEqual(result.gaps,gaps.map(v=>v/2000000));
  for(const [i,f] of result.frames.entries()) {
    const r = timing.send[i];
    assert.deepEqual([f.start-result.zero,f.end-result.zero],r.tx);
    for(const k of ["report","fcs","visible","overlap"]) assert.equal(f[k],r[k]);
  }
  const retry = result.polls.find(x=>x.retry);
  assert.equal(Boolean(retry),run.lost_ack);
  const poll = result.polls[3], frame = result.frames[0];
  for(const [data,offset,bit] of [[wave.host,poll.token.k+4,4],[wave.device,poll.reply.k+75,4],
                                  [wave.host,frame.start+8,16],[wave.host,frame.end-2,16]]) {
    data[offset*6+2] ^= bit;
    assert.throws(()=>reader.inspect(wave,cfg,run.reports,run.lost_ack,ps));
    data[offset*6+2] ^= bit;
  }
  return {mode,ps,reports:run.reports,lost:run.lost_ack,host:run.host,device:run.device,
          samples:run.host_cycles+run.device_cycles,packets:result.packets.length,
          retry:retry?.sof??null,fcs:result.frames.map(f=>f.fcs),
          overlap:result.frames.map(f=>f.overlap)};
}
(async()=>{
  assert.ok(folders.length);
  const trials = [];
  for(const folder of folders) {
    const started = performance.now();
    trials.push(await one(folder));
    console.error(folder,Math.round(performance.now()-started),"ms");
  }
  console.log(JSON.stringify({wasm:wasm && await clock.digest(wasm),inputs:await clock.digest(readFileSync(input)),trials},null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
