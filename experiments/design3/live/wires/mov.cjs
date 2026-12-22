// SPDX-License-Identifier: Apache-2.0
// Same PIO image in three modes. Only a mode bit or a hidden TX bit changes.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const {inflateSync} = require("node:zlib");
const {createHash} = require("node:crypto");
const {spawnSync} = require("node:child_process");
const assert = require("node:assert/strict");
const lab = require("../sim.js"), asm = require("../asm/assembler.js");
const wires = require("./connect.js");
const moduleBytes = process.env.LIVE_WASM ? fs.readFileSync(process.env.LIVE_WASM) :
  inflateSync(Buffer.from(require("../image.json").model,"base64"));
const mod = new WebAssembly.Module(moduleBytes);
const hash = data => createHash("sha256").update(data).digest("hex");
const fresh = () => lab.instantiate(mod);
const file = name => fs.readFileSync(path.join(__dirname,name+".pio"),"utf8");
const source={a:file("send"),b:file("answer"),helper:file("force"),right:null,n:256};
const [e1,c2]=process.argv.slice(2);
assert.ok(e1 && c2,"mov.cjs E1-binary C2-binary");
const rows=[];
let clocks=0, c2clocks=0, controls=0;
function identical(sim,tape) {
  const p=spawnSync(sim,[],{input:tape,encoding:"utf8"});
  assert.equal(p.status,0,String(p.error || p.stdout || p.stderr));
  assert.equal(p.stdout,tape.length/16+" clocks identical\n");
}
function check(x,y,address,mask) {
  assert.equal(x.length,y.length);
  let changed=0;
  x.forEach((v,i)=>{
    if(v===y[i]) return;
    assert.equal(i%16,6);
    assert.equal(x[i-2],2);
    assert.equal(x[i-1],address);
    assert.equal(v^y[i],mask);
    changed++;
  });
  assert.equal(changed,1);
}
for(const [bit,word] of [...Array.from({length:8},(_,i)=>[i,0xa6]),[0,255],[2,0],[5,0x56],[6,0x81]]) {
  const modes=["mov-old","mov-release","mov-drive"];
  const runs=modes.map(mode=>wires.run(lab,fresh,asm,{...source,bit,left:word,mode}));
  const uploads=runs.map(r=>r.quiet[0].tape.slice(0,280*16));
  check(uploads[0],uploads[1],0x6a,0x40);
  check(uploads[1],uploads[2],0x36,8);
  for (const r of runs) {
    assert.deepEqual(r.quiet[0].scan.map(p=>p[0]&6),runs[0].quiet[0].scan.map(p=>p[0]&6));
    for(const chip of [...r.quiet,...r.trace]) {
      identical(e1,chip.tape);
      clocks+=chip.tape.length/16;
      if (r===runs[0] || chip===r.quiet[1] || chip===r.trace[1]) {
        identical(c2,chip.tape);
        c2clocks+=chip.tape.length/16;
      }
    }
  }
  assert.deepEqual(runs[0].quiet.map(s=>s.scan),runs[2].quiet.map(s=>s.scan));
  const replies=runs.map(r=>r.quiet.map(chip=>chip.status.rx.map(x=>x>>>24)));
  const expected=word|1<<bit;
  assert.deepEqual(replies[1],[[255-expected],[expected]]);
  assert.deepEqual(replies[0],replies[2]);
  if(bit<7) assert.deepEqual(replies[0],[[],[]]);
  const signals=runs.map(r=>r.quiet[0].scan.map(s=>s[0]));
  const first=signals[0].findIndex((s,i)=>s!==signals[1][i]);
  if(bit<7) {
    assert.equal(first,17+14*bit);
    const reference=runs[1].quiet[0].tape;
    for(const upload of [uploads[0],uploads[2]]) {
      const wrong=reference.slice();
      wrong.set(upload);
      const p=spawnSync(e1,[],{input:wrong,encoding:"utf8"});
      assert.equal(p.status,1);
      assert.ok(p.stdout.startsWith("clock "+(280+first)+":"),p.stdout);
      controls++;
    }
  }
  rows.push({bit,word,first,replies,sha256:runs.map(r=>r.quiet.map(chip=>hash(chip.tape)))});
}
console.log(JSON.stringify({wasm:hash(moduleBytes),clocks,c2clocks,controls,rows},null,2));
