// SPDX-License-Identifier: Apache-2.0
// No packages, server, browser or chip software. Verify the optional model
// against an independent Verilog simulator and the existing pin receipts.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {spawnSync} = require("node:child_process");
const api = require("./sim.js");
const read = file => fs.readFileSync(path.join(__dirname,file));
const parse = file => JSON.parse(read(file));
const expand = field => zlib.inflateSync(Buffer.from(field,"base64"));
const hash = raw => createHash("sha256").update(raw).digest("hex");
const examples = parse("../viewer/roundtrip.json");
const alarm = parse("warning.json"), edges = parse("edges.json");
const upload = expand(examples[0].tape).subarray(0,16*2148);
const base = Uint8Array.from(expand(alarm.setup));
const native = process.argv.slice(2);
let asset;
if (process.env.LIVE_WASM) {
  asset = fs.readFileSync(process.env.LIVE_WASM);
} else {
  const data = parse("image.json");
  asset = expand(data.model);
  assert.equal(hash(asset),data.sha256);
  assert.equal(hash(read("words.py")),data.core);
  assert.equal(parse("../identity.json").variants[data.variant.toLowerCase()].src,data.source);
}
const compiled = new WebAssembly.Module(asset);
assert.deepEqual(WebAssembly.Module.imports(compiled),[]);
assert.equal(hash(base),alarm.sha256);
assert.equal(hash(upload),examples[0].setup_sha256);
const fresh = () => api.instantiate(compiled);
const results = {};
function verify(key,tape) {
  assert(tape.byteLength && tape.byteLength%16 === 0);
  assert(!(key in results));
  const clocks = tape.byteLength/16;
  for (const simulator of native) {
    const test = spawnSync(simulator,[],{input:tape,encoding:"utf8",timeout:180000});
    assert.equal(test.status,0,[simulator,key,test.error,test.stdout,test.stderr].join(" "));
    assert.equal(test.stdout,clocks+" clocks identical\n");
  }
  results[key] = {clocks,sha256:hash(tape)};
  console.error(key,clocks,"clocks",native.length,"external matches");
}
function accept(tape,device) {
  const view = new DataView(tape.buffer,tape.byteOffset,tape.length);
  const core = device();
  core.boot();
  for(let off=0; off<tape.length; off+=16) {
    const flags=tape[off+4], value=view.getUint32(off+6,true);
    const pins=core.tick(view.getUint16(off,true),view.getUint16(off+2,true),flags,tape[off+5],value);
    if (flags & 8) assert.equal(core.readback()>>>0,value,"read "+off/16);
    assert.equal(pins,view.getUint16(off+10,true) | tape[off+12]<<16,"pins "+off/16);
  }
}
function validateReference() {
  for (const example of examples) {
    const tape = expand(example.tape);
    assert.equal(hash(tape),example.replay_sha256);
    assert.equal(hash(tape.subarray(0,upload.length)),hash(upload));
    accept(tape,fresh);
    verify("recorded-"+example.name,tape);
    const {record,tape:live} = api.arm(fresh(),upload)(example.request,example.reply,example.fault);
    for (const key in record) if (!["auto","name"].includes(key))
      assert.deepEqual(record[key],example[key],key);
    // Independent reply sender has the same ppm but zero edge jitter.
    // Only the sliced receive signal has permission to vary.
    assert.equal(tape.length,live.length);
    for (let i=0; i<live.length; i++) {
      const mask = i%16===0 || i%16===2 ? 64 : 0;
      assert.equal((live[i]^tape[i])&~mask,0,"different clock "+(i>>4));
    }
    verify("generated-"+example.name,live);
  }
}
function validateNewData() {
  const inputs = ["0011223344556677","ffff00fcffc3ffff","10fe20304050607f",
                  "abababababababab","ffeeddccbbaa9988","ffffffffffffffff"];
  for (const [i,word] of inputs.entries()) {
    const response = i%2 ? null : inputs[(i+3)%inputs.length];
    const computed = response ?? Buffer.from(word,"hex").reverse().map(v=>v^165).toString("hex");
    const {record,tape} = api.arm(fresh(),upload)(word,response);
    assert(record.completed);
    assert.equal(record.reply,computed);
    assert.equal(record.usb[4].bytes.slice(2,18),computed);
    assert.equal(record.usb[1].bytes.slice(2,18),word);
    assert(!examples.some(e => e.request === word));
    verify("fresh-"+i,tape);
  }
  for (const fault of ["usb_crc","udp","no_ack"]) {
    const {record,tape} = api.arm(fresh(),upload)(inputs[2],null,fault);
    assert(!record.completed);
    assert.equal(Boolean(record.tx),fault !== "usb_crc");
    assert.equal(Boolean(record.usb[4]),fault === "no_ack");
    verify("fault-"+fault,tape);
  }
}
function validateWarnings() {
  for (const [time,runs] of Object.entries(edges)) {
    for (const [key,expected] of Object.entries(runs)) {
      const args = [base,alarm,Number(time),key[0]==="1",key[1]==="1"];
      const a=api.warning(fresh(),...args);
      const b=api.warning(fresh(),...args,false);
      assert.equal(a.request,expected.request);
      assert.equal(a.release,expected.release);
      assert.equal(b.release,a.release);
      assert.deepEqual(a.starts,b.starts);
      assert.equal(hash(a.samples),expected.pins);
      assert.equal(hash(a.tape.subarray(base.length)),expected.service);
      for (let n=base.length;n<a.tape.length;n+=16) {
        for(const i of [0,1,2,3,10,11,12]) assert.equal(a.tape[n+i],b.tape[n+i]);
        assert.equal(b.tape[n+4],0);
      }
      verify("read-"+time+"-"+key,a.tape);
      verify("idle-"+time+"-"+key,b.tape);
    }
  }
}
function validatePrograms() {
  const asm=require("./asm/assembler.js"), ends=require("./wires/connect.js");
  const source=f=>read("wires/"+f+".pio").toString("utf8");
  const conf={a:source("send"),b:source("answer"),helper:source("force"),right:null,n:256};
  let index=0;
  for(const row of parse("wires/results.json")) {
    const opts={...conf,left:row.input,mode:row.mode,bit:row.bit};
    const r=ends.run(api,fresh,asm,opts);
    assert.deepEqual(r.quiet.map(item=>item.status),row.status);
    for (const [name,tapes] of [["quiet",r.quiet],["read",r.trace]]) {
      for(const [i,item] of tapes.entries()) {
        assert.equal(hash(item.tape),row[name][i]);
        verify("protocol-"+index+"-"+name+"-"+i,item.tape);
      }
    }
    index++;
  }
  assert.equal(index,14);
  for(const [name,edit,back] of [["early",conf.b.replace("nop [3]","nop [0]"),0],
                                ["echo",conf.b.replace("!x","x"),0xa6]]) {
    const r=ends.run(api,fresh,asm,{...conf,b:edit,mode:"off",left:0xa6,bit:0});
    assert.deepEqual(r.quiet[0].status.rx,[back*0x1000000]);
    for(const [i,item] of r.quiet.entries()) verify("edit-"+name+"-"+i,item.tape);
  }
}

function validateLessons() {
  const lessons = require("../learn/translate.js");
  const reference = file=>expand(parse("../learn/evidence/"+file+".json").tape);
  const programmed = reference("fair"), setup = programmed.subarray(0,485*16);
  const a = Array.from({length:15},(_,i)=>(i+1).toString(16));
  const all = a.map(x=>a.map(y=>x+y).join("")).join("");
  const trials = [
    [0, "4fb3128de60a95c", all+"7"+all, 359],
    [161, "fedcba987654321", a.join(""), 198],
    [162, "000000000000000", "17f".repeat(11), 395],
    [197, "fffffffffffffff", "1", 360]
  ];
  let clocks=0;
  for(const [p,mapping,keys,release] of trials) {
    const apply = lessons.prepare(api,fresh,setup);
    const plan = lessons.lessons(mapping,keys,p), {fair,fixed}=apply(plan);
    assert.equal(fair.ready[1]-1-fair.request,release);
    assert.equal(fair.replies.length,keys.length);
    assert.equal(fixed.ready.length,0);
    assert.equal(fair.tape.length/16,1154+plan.levels.length);
    assert.equal(fixed.tape.length/16,961+plan.levels.length);
    for(const [label,item] of [["fair",fair],["priority",fixed]]) {
      clocks+=item.tape.length/16;
      verify("teaching-"+p+"-"+label,item.tape);
    }
    if(!p) {
      const n = (plan.levels.length + 485)*16;
      assert.equal(hash(programmed.subarray(0,n)),hash(fair.tape.subarray(0,n)));
      assert.equal(hash(reference("priority")),hash(fixed.tape));
    }
    assert.throws(()=>apply(plan),/again/);
  }
  assert.throws(()=>lessons.lessons("0".repeat(15),"0",10),/keys/);
  assert.throws(()=>lessons.lessons("0".repeat(15),"1",198),/phase/);
  assert.equal(clocks,18168);
}

function negative() {
  const control = expand(examples[0].tape);
  const damaged = Buffer.from(control);
  damaged[damaged.length-10] ^= 1;
  assert.throws(()=>accept(damaged,fresh),/read /);
  assert.throws(()=>api.arm(fresh(),upload)("01zz",null),/hex/);
  assert.throws(()=>api.warning(fresh(),base,alarm,9,true,true),/clock/);
  const setup = Uint8Array.from(upload);
  setup[10] ^= 1;
  assert.throws(()=>api.arm(fresh(),setup),/Setup outputs/);
}
validateReference();
validateNewData();
validateWarnings();
validatePrograms();
validateLessons();
negative();
assert.equal(Object.keys(results).length,129);
const clocks = Object.values(results).reduce((a,r)=>a+r.clocks,0);
assert.equal(clocks,21*12391+40*2908+60*544+18168);
console.log(JSON.stringify({circuits:native.length, module:hash(asset),clocks,results},null,2));
