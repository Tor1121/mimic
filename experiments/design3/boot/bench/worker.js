// SPDX-License-Identifier: Apache-2.0
// The worker has only stimulus inputs and the compiled package. It never
// receives the example recording, the reference outputs or a memory image.
"use strict";
let state = "off", board, mode, ps, hashes;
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
      const cfg = data[mode].config;
      const wasm = await bench.decompress(message.model);
      if (await bench.digest(wasm)!==message.identity) throw Error("Model checksum failed");
      board = await bench.start(wasm,data,mode,ps,progress);
      state = "ready";
      notify("ready",{prefix:board.prefix,h:cfg.host_cut,d:cfg.armed});
    } else if ((state==="ready" && message.action==="send") ||
               (state==="between" && message.action==="more")) {
      state = "sending";
      const {reports,loss} = message;
      const execute = message.action==="send" ? board.run : board.more;
      const waves = execute(reports,loss,progress);
      const result = reader.inspect(waves,waves.window,reports,loss,ps);
      hashes = {host:await bench.digest(waves.host),device:await bench.digest(waves.device)};
      state = waves.groups.length===3 ? "done" : "between";
      const data = {mode,ps,loss:waves.groups.some(g=>g.loss),reports:waves.groups.flatMap(g=>g.reports),
                    recorded:false,hashes,result};
      // Keep the original recording until the next choice. The simulation
      // retains both package instances, their pin states and clock phases.
      const arrays = state==="between" ? {host:waves.host.slice(),device:waves.device.slice()} :
                                         {host:waves.host,device:waves.device};
      postMessage({stage:"done",data,arrays},[arrays.host.buffer,arrays.device.buffer]);
    } else throw Error("Clock sequence out of order");
  } catch(error) {
    state = "error";
    notify("error",{message:String(error.message || error)});
  }
};
