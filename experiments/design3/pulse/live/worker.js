// SPDX-License-Identifier: Apache-2.0
// No examples, expected values or snapshots are sent to this worker.
"use strict";
let pair, altered, state = "off", count = 0;
async function digest(data) {
  return line.hex(new Uint8Array(await crypto.subtle.digest("SHA-256",data)));
}
self.onmessage = async ({data})=>{
  try {
    if(data.action==="boot"){
      line.need(state==="off" && typeof data.changed==="boolean","Already programmed");
      state = "booting";
      altered = data.changed;
      receive.program(data.plan.service);
      pair = chips.boot(data.model,data.plan,altered);
      const [tx,rx,model] = await Promise.all([digest(pair.txTape),digest(pair.rxTape),digest(data.model)]);
      pair.txTape = pair.rxTape = null;
      state = "ready";
      postMessage({event:"ready",model,tx,rx,changed:altered});
    } else {
      line.need(data.action==="send" && state==="ready","Program both chips first");
      state = "sending";
      const body = line.encode(data.id,data.channels);
      const {tx,rx,wave,wire,replies} = chips.send(pair,body);
      const fifo = receive.decode(replies);
      receive.compare(wire,fifo);
      line.need(wire.crc===line.checksum(body),"Transmitter check differs from input");
      line.need(wire.body===(altered ? "fedcba9876543210".repeat(2) : line.hex(body)),
                "Transmitted bits do not match the loaded program");
      const [pulse,txDigest,rxDigest] = await Promise.all([digest(wave),digest(tx),digest(rx)]);
      state = "ready";
      postMessage({event:"frame",wire,fifo,source:line.hex(body),pulse,raw:wave,
                   changed:altered,recorded:false,index:++count,replies,txDigest,rxDigest},
                  [wave.buffer]);
    }
  } catch(error) {
    state = "failed";
    postMessage({event:"error",reason:error.message});
  }
};
