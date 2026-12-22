// SPDX-License-Identifier: Apache-2.0
// Optional independent cross-check. Supply CXXRTL first, then the freestanding build.
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {createHash}=require("node:crypto");
const open=name=>new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(name))).exports;
const [a,b]=process.argv.slice(2).map(open);
a._initialize();
let seed=173, comparisons=0;
const digest=createHash("sha256");
const item=Buffer.alloc(4);
function compare(x) {
  const y=a.receive(x),z=b.receive(x);
  if(y!==z)throw Error(JSON.stringify({i:comparisons,x,y,z}));
  item.writeUInt32LE(y);
  digest.update(item);
  comparisons++;
}
for(let test=0;test<4;test++){
  a.reset_port(); b.reset_port();
  for(let j=0;j<65536;j++){
    seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;
    const x=(seed&(test?62:63))|Number(j%257===0);
    for(let k=0;k<=test;k++)compare(x);
  }
}
const hash=digest.digest("hex");
assert.equal(comparisons,655360);
assert.equal(hash,"ff81883487a65c2bb55d2be32c6740ff30c4911c920e2ade5482563c319a337b");
console.log(comparisons,hash);
