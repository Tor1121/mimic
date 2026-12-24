// SPDX-License-Identifier: Apache-2.0
"use strict";
(() => {
  const el = id=>document.getElementById(id);
  const set = (id,v)=>{el(id).textContent=v;};
  const bundle = JSON.parse(el("bundle").textContent);
  const clock = n=>n.toLocaleString("en-US");
  const word = n=>n.toString(16).toUpperCase().padStart(4,"0");
  const bytes = s=>s.toUpperCase().match(/../g).join(" ");
  const group = document.querySelectorAll("[data-model]");
  let worker,mode = "record",changed = false,model = 62,shown,pos,ready;
  const inputs = [];
  for (let i=1;i<=8;i++) {
    const label = document.createElement("label");
    label.textContent = "C"+i;
    const range = document.createElement("input");
    const value = document.createElement("input");
    for (const box of [range,value]) {
      box.type = box===range ? "range" : "number";
      box.id = (box===range ? "slider" : "ch")+i;
      box.min = 1; box.max = 2046; box.step = 1; box.value = 1024;
      box.setAttribute("aria-label","Channel "+i+(box===range ? " slider" : " value"));
    }
    value.inputMode = "numeric"; value.required = true;
    label.htmlFor = value.id;
    range.oninput = ()=>{value.value = range.value;};
    value.oninput = ()=>{if(value.validity.valid) range.value=value.value;};
    const row = document.createElement("div");
    row.className = "control";
    row.append(label,range,value);
    el("channels").append(row);
    inputs.push({range,value});
  }
  function center() {
    for (const c of inputs) c.value.value=c.range.value=1024;
  }
  el("center").onclick=center;
  function state(next,text) {
    mode=next;
    const choices = next==="record";
    const enabled = next==="ready";
    const busy = next==="loading" || next==="sending";
    el("reset").hidden=choices;
    el("presets").hidden=!choices;
    el("idinput").hidden=choices;
    el("boot").hidden=!choices;
    el("run").hidden=choices || next==="loading";
    el("busy").hidden=!busy;
    el("center").hidden=!enabled;
    for(const id of ["run","model","channels"]) el(id).disabled=!enabled;
    for(const id of ["change","correct"]) el(id).disabled=!choices;
    el("error").hidden=next!=="failed";
    set("state",text);
  }
  function fail(message) {
    worker?.terminate();
    worker=null;
    state("failed","Stopped. Reset to try again.");
    set("error",message);
  }
  async function inflate(raw) {
    const stream = new Blob([Uint8Array.from(atob(raw),s=>s.charCodeAt(0))]).stream();
    return new Uint8Array(await new Response(stream.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  }
  async function digest(data) {
    const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256",data));
    return Array.from(bytes,v=>v.toString(16).padStart(2,"0")).join("");
  }
  function details() {
    el("hashes").replaceChildren();
    const rows = [["Circuit SHA-256",bundle.modelHash],["Wire SHA-256",shown.pulse],
                  ["Frame slot",shown.index.toString()],["Sender setup",clock(bundle.plan.tx.start)+" clocks"],
                  ["Receiver setup",clock(bundle.plan.rx.start)+" clocks"]];
    if(!shown.recorded) rows.push(["Sender pins",shown.txDigest],["Receiver pins",shown.rxDigest]);
    for(const [k,v] of rows) {
      const title = document.createElement("dt"), val = document.createElement("dd");
      title.textContent=k;val.textContent=v;el("hashes").append(title,val);
    }
  }
  function chart(index) {
    const {marks,inserted} = shown.wire, n=marks.length;
    pos=Math.min(n-1,Math.max(0,Math.round(index)));
    const width = Math.max(el("graph").clientWidth,230);
    const count = width<410 ? 10 : 12;
    const x0 = pos>=n-9 ? n-count : Math.min(n-count,Math.max(0,pos-Math.floor(count/2)));
    const subset=marks.slice(x0,x0+count);
    const a=subset[0].low, b=subset.at(-1).high+384;
    const x = t=>4+(width-8)*(t-a)/(b-a);
    const mint="#a8ebcd",gold="#ffcd81",ivory="#eaf5f3";
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 "+width+" 128");
    svg.setAttribute("aria-label","Pulses "+x0+" to "+(x0+count-1)+", bit values "+subset.map(v=>v.bit).join(" "));
    svg.setAttribute("role","img");
    function draw(tag,attrs,txt) {
      const child=document.createElementNS(svg.namespaceURI,tag);
      for(const [k,v] of Object.entries(attrs)) child.setAttribute(k,v);
      if(txt!==undefined) child.textContent=txt;
      svg.append(child);
      return child;
    }
    const numberSize = width<355 ? 10 : 12;
    for(const [j,mark] of subset.entries()) {
      const i=j+x0, left=x(mark.low), right=x(mark.high+384);
      const color=mark.kind==="Stuffed zero" ? gold : mark.kind.endsWith("flag") ? mint : ivory;
      if(i===pos) draw("rect",{x:left,y:3,width:right-left,height:118,fill:color,opacity:.14,rx:4});
      draw("path",{d:"M"+left+" 32 V101",stroke:"#395857","stroke-dasharray":"2 4"});
      draw("path",{d:"M"+left+" 37 V84 H"+x(mark.high)+" V37 H"+right,
                   stroke:color,fill:"none","stroke-width":2,"stroke-linejoin":"round"});
      draw("text",{x:(left+right)/2,y:21,fill:color,"font-size":15,
           "text-anchor":"middle","font-weight":700},mark.bit);
      if(i===pos || width>=425 || j%2===0) draw("text",{x:(left+right)/2,y:113,
         fill:i===pos ? color : "#a5c0bb","text-anchor":"middle","font-size":numberSize},i);
      if(i===pos || inserted.includes(i)) draw("rect",{x:left+1,y:91,width:right-left-2,height:3,rx:1,fill:color});
      const hit = draw("rect",{class:"hit",x:left,y:0,width:right-left,height:124,fill:"transparent"});
      hit.onclick=()=>chart(i);
    }
    el("graph").replaceChildren(svg);
    const point=marks[pos], span=point.high-point.low;
    set("pulsePos","Pulse "+pos+" of 0–"+(n-1));
    set("kind",point.kind+" · "+point.bit);
    el("kind").className=inserted.includes(pos) ? "stuff" : "";
    set("tick",clock(point.low)+"–"+clock(point.high)+" · low "+(span/48)+" µs");
    set("wiretitle",x0+count===n ? "The last pulses" : x0===0 ? "The first pulses" : "Wire samples");
    el("index").max=n-1;
    el("index").value=pos;
    el("index").setAttribute("aria-valuetext",point.kind+", pulse "+pos+", value "+point.bit);
    el("previous").disabled=pos===0;
    el("next").disabled=pos===n-1;
    for (const [id,selected] of [["first",x0===0],["end",x0+count===n],["payload",x0>0 && x0+count<n]])
      el(id).setAttribute("aria-pressed",String(selected));
    const explanation=el("alignment");
    explanation.replaceChildren();
    if(inserted.includes(n-9) && x0+count===n) {
      const strong=document.createElement("strong");
      strong.textContent="Two zeros matter here. ";
      explanation.append(strong,"The check ends in five ones. Pulse "+(n-9)+
        " is the inserted zero. Start there and the next eight bits read 3F. Start at pulse "+(n-8)+
        " and the closing flag reads 7E."+(shown.recorded ? " An external decoder reported a header error. The receiving chip tracked both zeros." : ""));
    } else if(inserted.includes(pos)) {
      explanation.textContent="Five one bits trigger an extra zero. The receiver discards this bit before assembling the bytes.";
    } else if(point.kind.endsWith("flag")) {
      explanation.textContent="Six ones between two zeros mark the flag 7E. The sender leaves the flag intact, even though it inserts zeros inside a message.";
    } else {
      explanation.textContent="A short low means zero. A long low means one. The high that follows lasts 8 µs. Select a pulse or drag the cursor to inspect the next bit.";
    }
  }
  function display(result) {
    shown=result;
    const {wire,fifo} = shown;
    set("origin",(shown.recorded ? "Recorded" : "Live "+shown.index)+" · "+(shown.changed ? "changed" : "original"));
    el("verdict").className=fifo.accepted ? "" : "bad";
    set("decision",fifo.accepted ? "Accepted" : "Rejected");
    const same = shown.source===fifo.body;
    set("why",!fifo.accepted ? "The data changed and the check stayed the same." :
        same ? "The check passed. All 16 bytes match the input." : "The check passed despite a change in the data.");
    set("modelOut",fifo.id);
    set("crc",word(fifo.crc));
    set("computed",word(wire.expected));
    set("residue",word(fifo.residue));
    set("interrupt","IRQ 0x"+fifo.irq.toString(16).toUpperCase()+
        " · Five FIFO words read over SPI"+(fifo.accepted ? "" : " · Rejected fields shown for diagnosis"));
    el("received").replaceChildren();
    fifo.channels.forEach((v,i)=>{
      const div=document.createElement("div"), value=document.createElement("strong");
      value.textContent=v;
      div.append("C"+(i+1),value);el("received").append(div);
    });
    set("bodyIn",bytes(shown.source));set("bodyOut",bytes(fifo.body));
    set("clock",wire.marks.length+" pulses · "+wire.inserted.length+" inserted "+(wire.inserted.length===1 ? "zero" : "zeros"));
    details();
    const n=wire.marks.length;
    chart(wire.inserted.includes(n-9) ? n-9 : n-8);
  }
  function recorded() {
    for(const option of group) option.setAttribute("aria-pressed",String(+option.dataset.model===model));
    el("model").value=model;
    el("correct").setAttribute("aria-pressed",String(!changed));
    el("change").setAttribute("aria-pressed",String(changed));
    set("insn",changed ? "4044" : "4004");
    set("explain",changed ? "Pack a counter instead of the input. The check still uses the pins." :
        "Pack four bits from the input pins. A second machine computes the check.");
    const found=bundle.samples[changed ? "changed" : "clean"].find(r=>parseInt(r.source.slice(0,2),16)===model);
    display(found);
  }
  for(const option of group) option.onclick=()=>{model=+option.dataset.model;recorded();};
  el("change").onclick=()=>{changed=true;recorded();};
  el("correct").onclick=()=>{changed=false;recorded();};
  el("previous").onclick=()=>chart(pos-1);
  el("next").onclick=()=>chart(pos+1);
  el("index").oninput=()=>chart(+el("index").value);
  el("first").onclick=()=>chart(0);
  el("payload").onclick=()=>chart(shown.wire.marks.findIndex(p=>p.kind==="Channel data"));
  el("end").onclick=()=>chart(shown.wire.marks.length-9);
  el("reset").onclick=()=>{
    worker?.terminate();worker=ready=null;
    center();state("record","Choose a recording or load both chips to enter your own values.");
    recorded();
  };
  el("boot").onclick=async()=>{
    try {
      state("loading","Programming two chips from reset. The recording stays visible during setup.");
      const blob = new Blob([bundle.worker],{type:"text/javascript"});
      const url=URL.createObjectURL(blob);
      const active = worker = new Worker(url);
      URL.revokeObjectURL(url);
      active.onerror=e=>{if(active===worker) fail(e.message || "Could not load the circuit worker.");};
      active.onmessage=({data})=>{
        if(active!==worker) return;
        if(data.event==="error") return fail(data.reason);
        if(data.event==="ready") {
          const receipt = bundle.summary[changed ? "changed" : "clean"];
          if(data.model!==bundle.modelHash || data.tx!==receipt.txBoot || data.rx!==receipt.rxBoot || data.changed!==changed)
            return fail("The setup hashes differ. No input has been sent.");
          ready=data;
          state("ready","Both chips are ready. Choose the inputs and send a frame.");
        } else if(data.event==="frame" && mode==="sending") {
          display(data);
          state("ready","Frame "+data.index+" complete. Change the values or send the same frame again.");
        } else fail("Unexpected simulation state.");
      };
      const circuit=await inflate(bundle.model);
      if(active===worker) active.postMessage({action:"boot",model:circuit,plan:bundle.plan,changed},[circuit.buffer]);
    } catch(error) {fail(error.message);}
  };
  el("send").onsubmit=e=>{
    e.preventDefault();
    if (mode!=="ready" || !ready) return;
    const id=el("model").valueAsNumber, channels=inputs.map(c=>c.value.valueAsNumber);
    state("sending","Clocking both chips through a full 9 ms slot. This can take a few minutes on a busy computer.");
    worker.postMessage({action:"send",id,channels});
  };
  function save(data,name,suffix,mime) {
    const file = new Blob([data],{type:mime}), url=URL.createObjectURL(file);
    const a=document.createElement("a");
    a.href=url;a.download=name+suffix;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  }
  function name(sample){
    return "mimic-"+(sample.recorded ? "recorded" : "live")+"-"+parseInt(sample.source.slice(0,2),16)+
       (sample.changed ? "-changed" : "-original");
  }
  el("saveWave").onclick=async()=>{
    const sample=shown;
    try {
      const wave=sample.recorded ? await inflate(sample.raw) : sample.raw;
      if(wave.length!==432000 || await digest(wave)!==sample.pulse) throw new Error("Wire hash mismatch.");
      save(wave,name(sample),".bin","application/octet-stream");
    } catch(error) {fail(error.message);}
  };
  el("saveJson").onclick=()=>{
    const {raw,...rest}=shown;
    const exportData={...rest,hz:48000000,slot:432000,model:bundle.modelHash,
      firstReceiverRead:240000,service:bundle.plan.service};
    save(JSON.stringify(exportData,null,2)+"\n",name(shown),".json","application/json");
  };
  new ResizeObserver(()=>{if(shown) chart(pos);}).observe(el("graph"));
  recorded();
})();
