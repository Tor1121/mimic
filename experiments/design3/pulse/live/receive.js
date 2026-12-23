// SPDX-License-Identifier: Apache-2.0
// The receiver only returns its decision and the five FIFO words over MISO.
"use strict";
const receive = ((L)=>{
  const {need,hex,unhex,unpack} = L;
  const read = [4,0x23,0x33,0x43,2,0x19,3,0x37,0x37,0x37,0x37,0x37];
  const write = [[0x80,0],[0x84,255],[0x82,0xffffffff],[0xa4,0],[0xb4,0],[0xc4,0],[0x80,0x707]];
  function data(raw) {
    const bytes = unhex(raw);
    need(bytes.length===5,"Missing register word");
    return new DataView(bytes.buffer).getUint32(1,true);
  }
  function program(service) {
    need(service.length===19,"Unexpected number of serial commands");
    let t = 240000;
    for (const [i,[at,ticks,mosi]] of service.entries()) {
      const request = unhex(mosi);
      need(at===t && ticks===(i<12 ? 8 : 6),"Unexpected serial timing");
      if (i<12) {
        need(request[0]===read[i] && data(mosi)===0,"Receiver read order");
      } else {
        const [register,value] = write[i-12];
        need(request[0]===register && data(mosi)===value,"Rearm command");
      }
      t+=42*ticks;
    }
    need(t===245796,"Service length");
  }
  function decode(replies) {
    need(replies.length===19,"Missing readback");
    const [irq,a,b,c,debug,state,level,...words] = replies.slice(0,12).map(data);
    need(a===21 && b===7 && c===27,"Receiver still running");
    need((irq===24 || irq===28) && debug===(1<<26),"Unexpected IRQ or stall");
    need(level===0x5000 && words.length===5 && words[4]<65536,"Expected five received words");
    const output = new Uint8Array(16), view = new DataView(output.buffer);
    for (let i=0;i<4;i++) view.setUint32(4*i,words[i],false);
    const residue = state>>>16;
    need((irq===24)===(residue===0),"Status and residue disagree");
    return {accepted:irq===24,irq,pc:[a,b,c],debug,residue,level,words,crc:words[4],
            body:hex(output),id:output[0],channels:unpack(output)};
  }
  function compare(wire,receiver) {
    need(wire.body===receiver.body && wire.crc===receiver.crc,"Wire and receiving FIFO disagree");
    need((wire.expected^wire.crc)===receiver.residue,"Receiver residue disagrees with pulse reader");
  }
  return {program,decode,compare};
})(typeof module==="undefined" ? line : require("./line.js"));
if (typeof module!=="undefined") module.exports = receive;
