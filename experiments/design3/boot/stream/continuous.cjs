// SPDX-License-Identifier: Apache-2.0
// Compare all pins on both sides of each uninterrupted clock boundary.
"use strict";
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {gunzipSync} = require("node:zlib");
const assert = require("node:assert/strict");
const B = require("../bench/clock.js");
const S = require("../bench/signals.js");
const D = require("../bench/decode.js");
const [stimulus,model,folder] = process.argv.slice(2);
const setup = JSON.parse(readFileSync(stimulus));
const read = name => JSON.parse(readFileSync(join(folder,name+".json")));
const raw = name => gunzipSync(readFileSync(join(folder,name+".gz")));
const staged = read("run"), trial = read("continuation"), checked = read("continuous");
const mode = staged.offset>0?"slower":"faster", cfg = setup[mode].config;
const wasm = model==="--inspect" ? null : readFileSync(model);
const delay = staged.delay_ps;
const plan = [staged,...trial.following];
async function run() {
  const ref = {}, history = [], report = {groups:[],module:wasm && await B.digest(wasm)};
  for(const side of ["host","device"]) {
    const main = raw(side), rest = raw("extra-"+side);
    assert.equal(await B.digest(main),staged[side]);
    assert.equal(await B.digest(rest),trial[side]);
    ref[side] = Buffer.concat([main,rest]);
    assert.equal(await B.digest(ref[side]),checked.hashes[side]);
  }
  const pair = wasm && await B.start(wasm,setup,mode,delay);
  if (pair) assert.throws(()=>pair.more(staged.reports,false),/No next/);
  for(const [i,row] of plan.entries()) {
    const config = B.windowFor(cfg,i);
    for(const key of ["slots","armed","host_cycles","device_cycles"]) {
      assert.deepEqual(config[key],row[key]);
    }
    let pins;
    if (pair) {
      if (i && history.some(g=>g.loss)) assert.throws(()=>pair.more(row.reports,true),/One ACK/);
      pins = i ? pair.more(row.reports,row.lost_ack) : pair.run(row.reports,row.lost_ack);
    } else {
      const external = S.inputs(config,row.reports,setup.jitter.map(B.unpack));
      const missing = checked.acks.find(a=>a.hidden && a.sof===20+7*i);
      const hidden = missing ? [missing.k-1,missing.end] : null;
      pins = {...external,hidden};
      for(const key of ["host","device"]) pins[key] = ref[key].subarray(0,6*row[key+"_cycles"]);
    }
    assert.equal(await B.digest(pins.rx),row.gpio6);
    history.push({reports:row.reports,loss:row.lost_ack,hidden:pins.hidden,details:pins.details});
    if (wasm) assert.deepEqual(pins.groups,history);
    else pins.groups = history;
    for(const key of ["host","device"]) {
      const limit = 6*row[key+"_cycles"];
      assert.ok(pins[key].length===limit && ref[key].subarray(0,limit).equals(pins[key]),
                "Changed "+key+" pins in group "+i);
    }
    const result = D.inspect(pins,config,row.reports,row.lost_ack,delay);
    assert.equal(result.polls.length,7*(i+1));
    assert.deepEqual(result.inputs.map(p=>p.raw),checked.incoming.slice(0,i+1).flat().map(p=>p.raw));
    assert.equal(result.frames.length,2*(i+1));
    for(const [n,f] of result.frames.entries()) {
      const expected = checked.send[n];
      assert.deepEqual([f.start,f.end],expected.tx);
      for(const key of ["report","fcs","overlap","visible"]) assert.equal(f[key],expected[key]);
    }
    assert.deepEqual(result.polls.filter(p=>p.ack).map(p=>[p.ack.k,p.ack.end,p.sof,p.reply.value,p.dropped]),
      checked.acks.filter(a=>a.sof<24+7*i).map(a=>[a.k,a.end,a.sof,a.report,a.hidden]));
    if (i===plan.length-1) {
      assert.equal(result.packets.length,checked.packets);
      assert.deepEqual(result.gaps, checked.turnaround_ticks.map(t=>t/2000000));
      const copy = [...history];
      copy[0] = {...copy[0],reports:["aaaaaaaaaaaaaaaa","bbbbbbbbbbbbbbbb"]};
      assert.throws(()=>D.inspect({...pins,groups:copy},config,row.reports,row.lost_ack,delay),/USB packet/);
    }
    report.groups.push({reports:row.reports,erased:row.lost_ack,host:config.host_cycles,
                        device:config.device_cycles,packets:result.packets.length,
                        frames:result.frames.length});
    console.error("group",i+1,"complete",result.frames.length,"frames");
  }
  assert.equal(plan.length,3);
  if (pair) assert.throws(()=>pair.more(staged.reports,false),/No next/);
  console.log(JSON.stringify({...report,...checked.hashes},null,2));
}
run().catch(e=>{ console.error(e);process.exitCode=1; });
