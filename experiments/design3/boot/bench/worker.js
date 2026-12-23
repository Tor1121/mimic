// SPDX-License-Identifier: Apache-2.0
// The worker has only stimulus inputs and the compiled package. It never
// receives the example recording, the reference outputs or a memory image.
"use strict";
let state = "off", board, cfg, mode, ps, hashes;
const notify = (stage, data={}) => postMessage({stage,...data});
const progress = (h,d,fraction) => notify("progress",{h,d,fraction});
self.onmessage = async event => {
  try {
    const message = event.data;
    if (state==="off" && message.action==="start") {
      state = "reset";
      mode = message.mode;
      ps = message.ps;
      const data = JSON.parse(message.plan);
      const wasm = await bench.decompress(message.model);
      if (await bench.digest(wasm)!==message.identity) throw Error("Model checksum failed");
      cfg = data[mode].config;
      board = await bench.start(wasm,data,mode,ps,progress);
      state = "ready";
      notify("ready",{prefix:board.prefix,h:cfg.host_cut,d:cfg.armed});
    } else if (state==="ready" && message.action==="send") {
      state = "sending";
      const {reports,loss} = message;
      const waves = board.run(reports,loss,progress);
      const result = reader.inspect(waves,cfg,reports,loss,ps);
      hashes = {host:await bench.digest(waves.host),device:await bench.digest(waves.device)};
      state = "done";
      const data = {mode,ps,loss,reports,recorded:false,hashes,result};
      const arrays = {host:waves.host,device:waves.device};
      postMessage({stage:"done",data,arrays},[arrays.host.buffer,arrays.device.buffer]);
    } else throw Error("Clock sequence out of order");
  } catch(error) {
    state = "error";
    notify("error",{message:String(error.message || error)});
  }
};
