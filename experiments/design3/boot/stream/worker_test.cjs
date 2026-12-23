// SPDX-License-Identifier: Apache-2.0
// Fast check of the message protocol only. Replace the chips and decoder
// with tiny fixtures. web_many.py checks the real page and both full traces.
"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {runInNewContext} = require("node:vm");
const {digest,decompress} = require("../bench/clock.js");
const file = readFileSync(process.argv[2],"utf8");
const bundle = JSON.parse(file.match(/<script id="data" type="application\/json">(.+?)<\/script>/s)[1]);
const worker = readFileSync(join(__dirname,"../bench/worker.js"),"utf8");
assert.ok(bundle.worker.endsWith(worker));
const {identity,model,plan} = bundle;
const start = {action:"start",mode:"slower",ps:5000,identity,model,plan};
const cfg = JSON.parse(plan).slower.config;
const prefix = {host:"host",device:"device"};

function instance() {
  const self = {}, posts = [], recorded = [], groups = [];
  let boots = 0;
  const fill = (reports,loss,progress) => {
    groups.push({reports,loss});
    progress(10,20,0.5);
    const host = new Uint8Array([1,groups.length]), device = new Uint8Array([2,groups.length]);
    recorded.push({host,device});
    return {host,device,groups,window:groups.length};
  };
  const bench = {digest,decompress,
    start:async (wasm,data,mode,delay) => {
      assert.equal(++boots,1);
      assert.equal(await digest(wasm),identity);
      assert.equal(data[mode].config.armed,cfg.armed);
      assert.equal(delay,5000);
      return {prefix,
        run(...args) { assert.equal(groups.length,0); return fill(...args); },
        more(...args) { assert.ok(groups.length>0); return fill(...args); }};
    }};
  const reader = {inspect: (pins,window) => {
    assert.equal(window,groups.length);
    return {length:pins.groups.length};
  }};
  const postMessage = (value,transfer=[]) => posts.push(structuredClone(value,{transfer}));
  runInNewContext(worker,{self,postMessage,bench,reader});
  return async (message,stage) => {
    posts.length = 0;
    await self.onmessage({data:message});
    const last = posts.at(-1);
    assert.equal(last.stage,stage,JSON.stringify(last));
    if (stage==="ready") assert.deepEqual(last,{stage,prefix,h:cfg.host_cut,d:cfg.armed});
    if (stage==="done") {
      assert.deepEqual(posts.map(e=>e.stage),["progress","done"]);
      assert.equal(last.data.loss,groups.some(g=>g.loss));
      assert.deepEqual(last.data.reports,groups.flatMap(g=>g.reports));
      assert.equal(last.data.result.length,groups.length);
      for (const side of ["host","device"]) {
        assert.equal(last.data.hashes[side],await digest(last.arrays[side]));
        assert.deepEqual([...last.arrays[side]],[side==="host"?1:2,groups.length]);
        assert.equal(recorded.at(-1)[side].length,groups.length===3?0:2);
      }
    }
    return last;
  };
}

(async () => {
  const send = {action:"send",reports:["a","b"],loss:false};
  const more = {action:"more",reports:["b","c"],loss:true};
  const first = instance();
  await first(start,"ready");
  await first(send,"done");
  await first(more,"done");
  await first({...more,reports:["c","d"],loss:false},"done");
  await first(more,"error");
  await instance()(send,"error");
  const next = instance();
  await next(start,"ready");
  await next(more,"error");
  const repeat = instance();
  await repeat(start,"ready");
  await repeat(send,"done");
  await repeat(send,"error");
  const reject = await instance()({...start,identity:"damaged"},"error");
  assert.match(reject.message,/checksum/);
  console.log("Worker startup, three transfers, snapshots, invalid transitions and checksum pass");
})().catch(error=>{ console.error(error); process.exitCode=1; });
