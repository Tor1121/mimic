// SPDX-License-Identifier: Apache-2.0
// A full serial boot and direct bus setup have different lengths.
// Compare all service clocks after plug-in. Validate the direct bus
// tapes independently, including the initial pin levels.
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const zlib=require("node:zlib");
const crypto=require("node:crypto");
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const signals=require("./bus.js");
const api=require("../../live/sim.js");
const link=require("./link.json");
const [config,folder,...sims]=process.argv.slice(2);
const image=JSON.parse(fs.readFileSync(config));
const hash=x=>crypto.createHash("sha256").update(x).digest("hex");
function unpack(name) {
  const data=image[name];
  const raw=zlib.inflateSync(Buffer.from(data.blob,"base64"));
  assert.equal(raw.length,data.size);
  assert.equal(hash(raw),data.sha256);
  return raw;
}
const setup={recorder:unpack("recorder"),uart:unpack("uart")};
const port=new WebAssembly.Module(unpack("spi"));
assert.deepEqual(WebAssembly.Module.imports(port),[]);
const asset=require("../../live/image.json");
const core=process.env.LIVE_WASM?fs.readFileSync(process.env.LIVE_WASM):
    zlib.inflateSync(Buffer.from(asset.model,"base64"));
if(!process.env.LIVE_WASM)assert.equal(hash(core),asset.sha256);
const model=process.env.LEVELS_ONLY==="1"?null:new WebAssembly.Module(core);
function start(module) {
  return new WebAssembly.Instance(module,{}).exports;
}
// Digest from an independent CXXRTL build of the same port. Include
// single-cycle glitches, incomplete commands and changing pin phases.
function stressSPI() {
  const p=start(port);
  let seed=173;
  const digest=crypto.createHash("sha256"), item=Buffer.alloc(4);
  for(let test=0;test<4;test++){
    p.reset_port();
    for(let j=0;j<65536;j++){
      seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;
      const pins=(seed&(test?62:63))|Number(j%257===0);
      for(let k=0;k<=test;k++){
        item.writeUInt32LE(p.receive(pins));
        digest.update(item);
      }
    }
  }
  assert.equal(digest.digest("hex"),"ff81883487a65c2bb55d2be32c6740ff30c4911c920e2ade5482563c319a337b");
}
stressSPI();
function replay(name,tape) {
  for (const program of sims) {
    const proc=spawnSync(program,[],{input:tape,encoding:"utf8"});
    assert.equal(proc.status,0,name+" "+program+" "+proc.stdout+" "+proc.stderr);
    assert.equal(proc.stdout,(tape.length/16)+" clocks identical\n");
  }
}
function levels(tape,offset) {
  const buffer=Buffer.from(tape), out=[];
  for(let i=offset*16;i<tape.length;i+=16) out.push(buffer.readUIntLE(i+10,3));
  return out;
}
const warm=Buffer.from(image.warm,"hex");
assert.equal(warm.length,14*3);
// Raw package records supply output levels only when the main WASM
// build is absent. No inputs are taken from those records, including
// the six cable bits that feed the compiled SPI state machine.
function reference(tape,pins) {
  const init=levels(tape,0);
  let i=0;
  return {boot:()=>0,tick:()=>i<init.length?init[i++]:pins[i++-init.length]};
}
let sum=0;
for (const [mode,want] of Object.entries(link.trials)) {
  const traces=fs.readFileSync(path.join(folder,mode+".trace"));
  assert.equal(hash(traces),want.trace_sha256);
  const rows=traces.toString().trim().split("\n").slice(link.service,-1)
    .map(s=>s.split(" ").map(x=>parseInt(x,16)));
  const first=rows.map(row=>row[0]&0xff071f);
  const second=rows.map((row,i)=>i<14?warm.readUIntLE(3*i,3):row[2]&0xf000);
  const entries=[reference(setup.recorder,first),reference(setup.uart,second)];
  const program=signals.plan(image,mode);
  const pair=signals.run(api,()=>model?api.instantiate(model):entries.shift(),start(port),setup,program);
  assert.deepEqual(pair.frames,want.frames);
  assert.equal(hash(pair.serial),want.serial_sha256);
  assert.equal(pair.to.length,link.clocks-link.plug);
  assert.equal(pair.tapes[0].length/16,396+rows.length);
  assert.equal(pair.tapes[1].length/16,130+rows.length);
  const p=levels(pair.tapes[0],396), q=levels(pair.tapes[1],130);
  for (let i=0;i<rows.length;i++) {
    assert.equal(p[i],first[i],"recorder "+mode+" "+i);
    assert.equal(q[i],second[i],"speaker "+mode+" "+i);
    if (i>=14) assert.equal(pair.to[i-14],rows[i][1],"cable "+mode+" "+i);
  }
  pair.tapes.forEach((data,i)=>replay(mode+"-"+i,data));
  sum+=rows.length;
  console.log(mode,pair.frames.length,pair.to.length,hash(pair.serial));
}
console.log("Service clocks",sum,"models",model?3:1,"native circuits",sims.length);
if (model) {
  const cases=[["00",3],["11ff",0],["ab0102",1],["785634",2]];
  for (const [message,line] of cases) {
    for (const mode of ["clean","lesson","jumper","missing-clock"]) {
      const program=signals.plan(image,mode,message,line,[7,7,7]);
      const pair=signals.run(api,()=>api.instantiate(model),start(port),setup,program);
      const expected=Array.from(Buffer.from(message,"hex"));
      for (const [i,packet] of pair.packets.entries()) {
        const want=expected.slice();
        if (mode==="lesson" || (mode==="jumper" && i===0)) want[0]^=16;
        if (mode==="missing-clock") want.pop();
        assert.equal(packet.lane,line);
        assert.deepEqual(packet.bytes,want);
      }
      pair.tapes.forEach((tape,i)=>replay(message+"-"+mode+"-"+i,tape));
    }
  }
  console.log("Fresh messages",cases.length*4);
}
