// SPDX-License-Identifier: Apache-2.0
// Bind the browser schedule and recorded examples to both package runs.
"use strict";
const fs = require("node:fs"), {join} = require("node:path");
const assert = require("node:assert/strict");
const {gunzipSync,gzipSync} = require("node:zlib");
const S = require("./setup.cjs"), R = require("./receive.js"), L = require("./line.js");

function inputs(trace) {
  const order = trace.spi.filter(r=>r[0]<trace.origin).map(r=>r.slice(0,3));
  const groups = Array.from({length:3},(_,i)=>{
    const t = trace.origin+i*L.period;
    const rows = trace.spi.filter(r=>r[0]>=t && r[0]<t+L.period);
    const relative = rows.map(([start,ticks,tx])=>[start-t,ticks,tx]);
    R.program(relative);
    return relative;
  });
  assert.deepEqual(groups[0],groups[1]);
  assert.deepEqual(groups[0],groups[2]);
  assert.equal(order.length+3*19,trace.spi.length);
  assert.equal(trace.clocks,trace.origin+3*L.period);
  return {rx:{start:trace.origin,commands:order},service:groups[0]};
}

function open(dir,name) {
  const file = join(dir,name+".json");
  const raw = fs.existsSync(file) ? fs.readFileSync(file) : gunzipSync(fs.readFileSync(file+".gz"));
  const trace = JSON.parse(raw);
  assert.equal(trace.name,name);
  return trace;
}

function normalized(dir) {
  const a = inputs(open(dir,"clean")), b = inputs(open(dir,"changed"));
  assert.deepEqual(a,b);
  return Buffer.from(JSON.stringify(a)+"\n");
}

function inspect(dir,both) {
  const raw = normalized(dir), control = JSON.parse(raw);
  assert.equal(both.setup,S.hash(raw));
  const plan = {...S.transmitters(),...control};
  const samples = {}, summary = {};
  for(const [name,trial] of Object.entries(both.trials)) {
    const trace = open(dir,name);
    const {info,tape,receipt} = S.original(name);
    assert.equal(trace.inputs[name+".bin"],receipt.pulse);
    assert.equal(trial.tx,receipt.pins);
    assert.equal(trial.pulse,receipt.pulse);
    assert.equal(trial.rxClocks,trace.clocks);
    assert.equal(trial.txClocks,receipt.cycles);
    assert.equal(trial.txStart,S.hash(tape.subarray(0,5*info.start)));
    assert.deepEqual(trace.spi.map(r=>r[3]),trial.boot.concat(...trial.steps.map(s=>s.replies)));
    assert.equal(trial.steps.length,3);
    const sampled = [];
    for (let i=0;i<trial.steps.length;i++) {
      const step = trial.steps[i], slot = trace.results[i], expected = slot.receipt;
      assert.equal(slot.start,trace.origin+i*L.period);
      assert.equal(slot.quiet,240000);
      assert.equal(slot.service,5796);
      assert.equal(slot.length,L.period);
      const a = 5*(info.start+i*L.period);
      const pins = tape.subarray(a,a+5*L.period);
      assert.equal(S.hash(pins),step.tx);
      const wave = new Uint8Array(L.period);
      for (let t=0;t<L.period;t++) wave[t] = (pins[t*5+2]>>5)&1;
      assert.equal(S.hash(wave),step.pulse);
      const wire = L.parse(wave), fifo = R.decode(step.replies);
      assert.deepEqual(fifo,step.fifo);
      R.compare(wire,fifo);
      assert.equal(expected.complete,true);
      for (const k of ["irq","pc","debug","words","residue","accepted","body","channels"])
        assert.deepEqual(fifo[k],expected[k]);
      assert.equal(fifo.id,expected.model_id);
      assert.equal(fifo.crc,expected.wire_crc);
      assert.equal(wire.marks.length,step.symbols);
      assert.deepEqual(wire.inserted,step.stuff);
      assert.equal(step.message,info.frames[i]);
      assert.equal(fifo.accepted,!info.changed);
      sampled.push({wire,fifo,source:step.message,pulse:step.pulse,
                    raw:gzipSync(wave,{level:9}).toString("base64"),
                    changed:info.changed,recorded:true,index:i+1,replies:step.replies});
    }
    samples[name] = sampled;
    summary[name] = {tx:trial.tx,pulse:trial.pulse,txBoot:trial.txStart,rxBoot:trial.rxStart,
      txClocks:trial.txClocks,rxClocks:trial.rxClocks,accesses:trace.spi.length,
      states:sampled.map(x=>[x.fifo.id,x.fifo.irq,x.fifo.residue])};
  }
  assert.deepEqual(Object.keys(samples).sort(),["changed","clean"]);
  return {plan,samples,summary};
}

if (require.main===module) {
  const [mode,dir,input] = process.argv.slice(2);
  if (mode==="stimulus") process.stdout.write(normalized(dir));
  else {
    assert.ok(["verify","pack"].includes(mode));
    const both = JSON.parse(fs.readFileSync(input));
    const result = inspect(dir,both);
    console.log(JSON.stringify(mode==="verify" ? result.summary : result,null,mode==="verify" ? 2 : 0));
  }
}
module.exports = {inputs,normalized,inspect};
