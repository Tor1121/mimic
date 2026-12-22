// SPDX-License-Identifier: Apache-2.0
// A fresh instance boots and finishes its upload before any new report is read.
const liveLab = (() => {
  const data = @@LAB_IMAGE@@;
  const inputs = ["labData","labBack","labFault","labRun"].map(el);
  const warningInputs = ["warnInput","warnRun","warnNow","warnLater"].map(el);
  let image, upload, run, previous, warnSetup;
  async function expand(value) {
    const raw = Uint8Array.from(atob(value), c => c.charCodeAt(0));
    const stream = new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  function message(value, error=false) {
    set("labNote",value);
    el("labNote").classList.toggle("error",error);
  }
  function fresh() {
    run = pinLab.arm(pinLab.instantiate(image), upload);
    for (const button of inputs) button.disabled = false;
  }
  async function init() {
    try {
      image = await WebAssembly.compile(await expand(data.model));
      upload = await expand(data.setup);
      warnSetup = await expand(data.warning.setup);
      fresh();
      warningInputs.forEach(b=>b.disabled=false);
      message(data.variant+" ready after "+fmt(upload.length/16)+" clocks. Enter 16 hex digits. Leave the reply blank to reverse the received bytes and XOR each with A5.");
      return true;
    } catch (e) {
      set("warnNote","The current browser supports recording playback only.");
      message("This browser could not run the embedded circuit. The seven recordings are available below. "+e.message,true);
      return false;
    }
  }
  function download(name, content) {
    const url = URL.createObjectURL(new Blob([content],{type:"application/octet-stream"}));
    const a = document.createElement("a");
    a.href=url;
    a.download=name;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  // Nanosecond-resolution classic PCAP. Each timestamp is the simulation
  // clock relative to launch. Keep Ethernet headers and strip the FCS.
  function capture(record) {
    const parts = [];
    function word(n) { parts.push(...[0,8,16,24].map(i=>n>>>i & 255)); }
    for (const n of [0xa1b23c4d,0x00040002,0,0,65535,1]) word(n);
    for (const packet of [record.tx,record.rx]) {
      const bytes = packet.bytes.slice(0,-8).match(/../g).map(b=>parseInt(b,16));
      for (const n of [0,Math.round(packet.start*1000/48),bytes.length,bytes.length]) word(n);
      parts.push(...bytes);
    }
    return new Uint8Array(parts);
  }
  function show() {
    if (previous) routeUi.show(previous.record);
  }
  on("labShow",show);
  on("labBinary",()=>download("mimic-"+previous.record.request+".bin", previous.tape));
  on("labPackets",()=>download("mimic-"+previous.record.request+".pcap",capture(previous.record)));
  el("labForm").onsubmit = e => {
    e.preventDefault();
    if (!run) return;
    const clean = id => el(id).value.replace(/\s+/g,"");
    const query=clean("labData"), answer=clean("labBack"), fault=el("labFault").value;
    const valid = input => /^[0-9a-f]{16}$/i.test(input);
    if (!valid(query) || (answer && !valid(answer))) {
      message("Use exactly eight hex bytes per word, for example 01 23 45 67 89 AB CD EF.",true);
      el(!valid(query) ? "labData" : "labBack").focus();
      return;
    }
    for (const button of inputs) button.disabled = true;
    message("Running 10,240 clocks with the host bus idle…");
    const simulate = run;
    run = null;
    setTimeout(()=>{
      try {
        previous = simulate(query,answer||null,fault||null);
        const r = previous.record;
        show();
        el("labShow").hidden = el("labBinary").hidden = false;
        el("labPackets").hidden = !r.tx;
        message(data.variant+" · "+fmt(previous.tape.length/16)+" clocks including setup and readback · IRQ 0x"+
                r.irq.toString(16).toUpperCase()+(r.tx?" · FCS "+r.tx.bytes.slice(-8).toUpperCase():" · No Ethernet drive"));
      } catch (e) {
        message("Run stopped. "+e.message,true);
      }
      try { fresh(); }
      catch(e) { message("Could not reload the circuit. "+e.message,true); }
    },0);
  };
  function runWarnings(rise) {
    if (!Number.isInteger(rise) || rise < 10 || rise > 300) {
      set("warnNote","Choose a whole clock from 10 to 300.");
      return;
    }
    el("warnInput").value = rise;
    warningInputs.forEach(b=>b.disabled=true);
    set("warnNote","Loading and running the four modes on the same inputs…");
    setTimeout(()=>{
      try {
        const results = {};
        for (const fair of [false,true]) for (const layers of [false,true]) {
          const key = Number(fair)+""+Number(layers);
          results[key] = pinLab.warning(pinLab.instantiate(image),warnSetup,data.warning,rise,fair,layers);
        }
        alarmUi.apply(results);
      } catch(e) {
        set("warnNote","Run stopped. "+e.message);
      }
      warningInputs.forEach(b=>b.disabled=false);
    },0);
  }
  on("warnNow",()=>runWarnings(196));
  on("warnLater",()=>runWarnings(197));
  on("warnRun",()=>runWarnings(el("warnInput").valueAsNumber));
  el("warnInput").onkeydown = e=>{
    if(e.key==="Enter")runWarnings(el("warnInput").valueAsNumber);
  };
  on("warnOriginal",()=>alarmUi.apply(null));
  on("warnSave",()=>{
    const r=alarmUi.current();
    download("mimic-warning-"+(r.request-4)+"-"+alarmUi.mode()+".bin",r.tape);
  });
  return {capture,download,expand,ready:init(),variant:data.variant,freshCore:()=>pinLab.instantiate(image)};
})();
