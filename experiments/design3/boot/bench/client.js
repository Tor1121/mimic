// SPDX-License-Identifier: Apache-2.0
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const bundle = JSON.parse($("data").textContent);
  const config = JSON.parse(bundle.plan);
  const fmt = v => v.toLocaleString("en-US");
  const display = text => text.toUpperCase().match(/../g).join(" ");
  const clean = s => s.replace(/\s+/g,"").toLowerCase();
  const label = (id,s) => { $(id).textContent = s; };
  const show = (id,visible) => { $(id).hidden = !visible; };
  const disabled = (id,off) => { $(id).disabled = off; };
  const node = (tag,t) => {
    const el = document.createElement(tag);
    el.textContent = t;
    return el;
  };
  let worker,workerURL,current,raw,frame,clockX,state="idle";
  const reportName = i => "ABCDEF"[i];
  const periods = {slower:"+93 ppm",faster:"−77 ppm"};
  function selected() {
    label("period",periods[$("mode").value]);
    label("cable",Number($("ps").value)/1000+" ns each way");
  }
  $("mode").onchange = $("ps").onchange = selected;
  function tableRow(target,values) {
    const row = document.createElement("tr");
    for (const value of values) row.append(node("td",value));
    target.append(row);
  }
  function pickPoll(index) {
    const p = current.result.polls[index];
    Array.from($("polls").children).forEach((button,i)=>button.setAttribute("aria-pressed",String(i===index)));
    const prefix = "Frame "+p.sof+" · ";
    let note;
    if (!p.ack) note = index%7===0 ?
      "The device rejects a frame with a bad UDP checksum. It replies NAK to the host." :
      "The device has no new report. It returns NAK and Ethernet stays quiet.";
    else if (p.retry) note = "The device repeats DATA0. The host sends another ACK and suppresses the duplicate network frame. The scope shows the original send.";
    else {
      const same = p.id>0 && current.reports[p.id-1]===p.reply.value;
      note = (same ? "The bytes repeat but the USB toggle changed. The host sends a new Ethernet frame. " :
        "The host accepts "+p.reply.kind+" and starts Ethernet while sending ACK. ")+
        (p.dropped ? "The ACK is hidden from the device." : "The ACK reaches the device.");
      choose(p.id);
    }
    if (p.retry) choose(p.id);
    label("note",prefix+note);
  }
  function plot() {
    const width = Math.max(252,$("wave").clientWidth), height = 176, left = width<420 ? 47 : 66;
    const count = frame.scope.length, dx = (width-left-7)/count;
    const pos = k => left+k*dx;
    clockX = x => Math.max(0,Math.min(count-1, Math.floor((x-left)/dx)));
    const a = frame.start-frame.origin, b = frame.ack.end-frame.origin;
    const svg = ['<svg viewBox="0 0 '+width+' '+height+'" role="img" aria-label="USB acknowledgment and Ethernet preamble on the host. Shaded time is simultaneous drive.">'];
    const line = (x1,y1,x2,y2,color,style="") => svg.push('<path d="M'+x1+' '+y1+' L'+x2+' '+y2+'" stroke="'+color+'" '+style+'/>');
    const text = (x,y,t,color,anchor="start") => svg.push('<text x="'+x+'" y="'+y+'" fill="'+color+'" text-anchor="'+anchor+'">'+t+'</text>');
    svg.push('<rect x="'+pos(a)+'" y="27" width="'+((b-a)*dx)+'" height="119" fill="#20504a" rx="2"/>');
    line(pos(a),20,pos(b),20,"#8bddbe");
    for(const k of [a,b]) line(pos(k),16,pos(k),147,"#8bddbe",'stroke-dasharray="3 4"');
    text(pos((a+b)/2),13,frame.overlap+" clocks","#9bf5cb","middle");
    const step = width<500 ? 20 : 10;
    for(let k=0;k<count;k++) {
      const x = pos(k);
      if ((k-a)%step===0 && x+11<width) {
        line(x,31,x,147,"#476a65");
        text(x,163,(k-a>0?"+":"")+(k-a),"#aacbc3","middle");
      }
    }
    for(const [channel,caption,color,y] of [[0,"USB","#93d0ff",58],[1,"ETH","#ffce86",116]]) {
      text(4,y+4,caption,color);
      line(left,y,width-7,y,"#53726d",'stroke-dasharray="2 4"');
      let path = "";
      for(let k=0;k<count;k++) {
        const v = frame.scope[k][channel];
        const yy = v<=0 ? y : v===1 ? y+16 : y-16;
        if (v<0) continue;
        if (!k || frame.scope[k-1][channel]<0) path += "M"+pos(k)+" "+yy;
        else path += "V"+yy;
        path += "H"+pos(k+1);
      }
      svg.push('<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="'+(width<500 ? 1.25 : 1.9)+'" stroke-linejoin="round"/>');
    }
    svg.push('<path id="mark" stroke="white" stroke-width="1.2" opacity="0.9"/></svg>');
    $("wave").innerHTML = svg.join("");
    const point = () => {
      const k = Number($("cursor").value), level = frame.scope[k], t = frame.origin+k;
      const u = ["idle","SE0","K","J"][1+level[0]];
      const net = ["idle","0","+","−"][1+level[1]];
      $("mark").setAttribute("d","M"+pos(k+.5)+" 29 V146");
      label("reading",fmt(t)+" · USB "+u+" · ETH "+net);
    };
    $("cursor").oninput = point;
    $("wave").onpointerdown = event => {
      $("cursor").value = String(clockX(event.clientX-$("wave").getBoundingClientRect().left));
      point();
    };
    point();
  }
  function choose(index) {
    frame = current.result.frames[index];
    const tag = reportName(index);
    Array.from($("scopeButtons").children).forEach((b,i) => b.setAttribute("aria-pressed",String(i===index)));
    label("oe",frame.overlap);
    label("active",frame.visible);
    $("cursor").max = frame.scope.length-1;
    $("cursor").value = frame.start-frame.origin+Math.floor(frame.overlap/2);
    label("explain","Report "+tag+" · Zero marks Ethernet enable at host clock "+fmt(frame.start)+
      ". USB has finished receiving the report. Its ACK overlaps the Ethernet preamble.");
    plot();
  }
  function render(data,arrays) {
    current = data;
    raw = arrays;
    const r = data.result, fresh = r.frames.length, retries = r.polls.filter(p=>p.retry).length;
    const cfg = config[data.mode].config;
    selected();
    label("badge",data.recorded ? "Recorded example" : "Live run complete");
    $("badge").className = data.recorded ? "" : "live";
    show("example",data.recorded);
    label("example",data===bundle.sample ? "See six reports, including repeated bytes →" : "Return to the two-report example");
    label("summary",fresh+" reports, "+retries+" "+(retries===1?"retry":"retries")+", "+fresh+" Ethernet frames");
    const drop = r.polls.find(p=>p.dropped);
    label("plan",periods[data.mode]+" · "+data.ps/1000+" ns each way · "+r.packets.length+
      " USB packets · "+(drop?"ACK hidden in frame "+drop.sof:"All ACKs delivered"));
    $("polls").replaceChildren();
    r.polls.forEach((p,i) => {
      const el = document.createElement("button");
      const title = p.retry ? "Retry" : p.id===null ? "NAK" : reportName(p.id);
      el.append(node("small",p.sof),document.createTextNode(title));
      el.className = p.retry ? "repeat" : p.ack ? "fresh" : "";
      el.setAttribute("aria-label","Frame "+p.sof+" "+title);
      el.onclick = ()=>pickPoll(i);
      $("polls").append(el);
    });
    $("body").replaceChildren();
    $("scopeButtons").replaceChildren();
    r.frames.forEach((f,i)=>{
      tableRow($("body"),[reportName(i)+" · DATA"+(i%2),display(f.report),f.fcs.toUpperCase()]);
      const button = node("button",reportName(i));
      button.id = reportName(i).toLowerCase();
      button.onclick = ()=>choose(i);
      $("scopeButtons").append(button);
    });
    label("verify","Every Ethernet frame passed IPv4, UDP and FCS checks. Both SPI ports stayed idle during all "+r.polls.length+" polls.");
    $("log").replaceChildren();
    for(const p of r.packets) tableRow($("log"),[fmt(Math.round(p.at)),p.device?"Device":"Host",p.kind,
      p.value===null ? "—" : p.value==="" ? "empty" : p.value]);
    $("hashes").replaceChildren();
    const count = name => fmt(arrays ? arrays[name].length/6 : data.counts?.[name] ?? cfg[name+"_cycles"]);
    for (const [k,v] of [["Model",bundle.identity],["Host · "+count("host")+" clocks",data.hashes.host],
                         ["Device · "+count("device")+" clocks",data.hashes.device]]) {
      $("hashes").append(node("p",k+" · SHA-256"),node("code",v));
    }
    show("device",!!arrays);
    show("host",!!arrays);
    label("downloadNote",arrays ? "Six bytes per local clock, compressed without loss." :
                                 "Run the chips to save both raw pin traces.");
    pickPoll(data===bundle.stream ? 10 : r.polls.length-4);
  }
  $("example").onclick = () => {
    if (current.recorded) render(current===bundle.sample ? bundle.stream : bundle.sample);
  };

  function download(content,filename,type) {
    const url = URL.createObjectURL(new Blob([content],{type}));
    const a = document.createElement("a");
    a.href = url;
    a.download = "mimic-"+(current.recorded ? "example-" : "live-")+filename;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),10000);
  }
  function pcap(frames) {
    // Nanosecond PCAP with Ethernet FCS and preamble removed.
    const out = new Uint8Array(24+frames.reduce((n,f)=>n+16+f.hex.length/2-4,0));
    const view = new DataView(out.buffer);
    let offset = 0;
    const word = value => { view.setUint32(offset,value,true); offset += 4; };
    [0xa1b23c4d,0x00040002,0,0,65535,1].forEach(word);
    frames.forEach(f => {
      const bytes = f.hex.slice(0,-8).match(/../g).map(x=>parseInt(x,16));
      [0,Math.round(f.start*1000/48),bytes.length,bytes.length].forEach(word);
      out.set(bytes,offset);
      offset += bytes.length;
    });
    return out;
  }
  $("packets").onclick = () => download(JSON.stringify({...current,model:bundle.identity,
      clock_hz:48000000,host_clock_origin:0},null,2)+"\n","events.json","application/json");
  $("frames").onclick = () => download(pcap(current.result.frames),"frames.pcap","application/vnd.tcpdump.pcap");
  for (const side of ["host","device"]) $(side).onclick = async () => {
    const stream = new Blob([raw[side]]).stream().pipeThrough(new CompressionStream("gzip"));
    download(await new Response(stream).arrayBuffer(),side+".bin.gz","application/gzip");
  };
  $("details").onclick = () => { $("about").focus(); $("about").scrollIntoView(); };
  $("shuffle").onclick = () => {
    for (const name of ["first","second"])
      $(name).value = Array.from(crypto.getRandomValues(new Uint8Array(8)),
        x=>x.toString(16).padStart(2,"0").toUpperCase()).join(" ");
  };
  function stop() {
    if (worker) worker.terminate();
    if (workerURL) URL.revokeObjectURL(workerURL);
    worker = workerURL = null;
  }
  function error(reason) {
    stop();
    state = "failed";
    disabled("payload",true);
    show("track",false);
    label("error",reason);
    label("status","The new result was withheld. Reset to try again.");
    show("error",true);
  }
  function reset() {
    stop();
    state = "idle";
    for (const key of ["mode","ps"]) disabled(key,false);
    disabled("payload",true);
    disabled("fault",false);
    label("firstLabel","Report A");
    label("secondLabel","Report B");
    label("faultLabel","Hide the first report ACK");
    $("send").className = "";
    show("start",true);
    show("next",false);
    show("reset",false);
    show("track",false);
    show("error",false);
    label("status","Start from reset. Enter your bytes once both SPI controllers have stopped.");
    render(bundle.sample);
  }
  function receive({data:msg}) {
    if (msg.stage==="progress") {
      $("progress").value = msg.fraction;
      label("counts",fmt(msg.h)+" host clocks · "+Math.floor(msg.fraction*100)+"%");
      const phase = state==="sending" ? "Sending and checking reports…" :
        msg.d>config[$("mode").value].config.switch ? "Switching the device program…" :
        msg.h>1520000 ? "Reading USB descriptors…" :
        msg.h>500000 ? "Resetting the USB bus…" : "Loading both chips over SPI…";
      if ($("status").textContent!==phase) label("status",phase);
    } else if (msg.stage==="ready") {
      state = "ready";
      label("status","Both startup traces match. SPI stopped after "+fmt(msg.d)+" device clocks. Choose your bytes.");
      disabled("payload",false);
      $("first").focus({preventScroll:true});
    } else if (msg.stage==="done") {
      const more = msg.data.reports.length<6;
      if (!more) stop();
      state = more ? "between" : "done";
      render(msg.data,msg.arrays);
      show("track",false);
      show("next",more);
      $("send").className = "";
      label("status",more ? "Verified. Both chips can continue without reset or SPI." :
            "Six reports verified in one run. Reset to start again.");
      if (innerWidth<=790) $("resultTitle").scrollIntoView({block:"start"});
    } else error(msg.message || "Unexpected response from simulation.");
  }
  $("start").onclick = () => {
    if (state!=="idle") return;
    state = "starting";
    show("reset",true);
    show("start",false);
    show("track",true);
    label("counts","0 host clocks");
    $("progress").value=0;
    for (const key of ["mode","ps"]) disabled(key,true);
    label("status","Starting two fresh instances of E1…");
    try {
      workerURL = URL.createObjectURL(new Blob([bundle.worker],{type:"application/javascript"}));
      worker = new Worker(workerURL);
      worker.onmessage = receive;
      worker.onerror = event=>error(event.message || "Cannot start the simulation worker.");
      worker.postMessage({action:"start",plan:bundle.plan,model:bundle.model,identity:bundle.identity,
                          mode:$("mode").value,ps:Number($("ps").value)});
    } catch(e) { error(e.message); }
  };
  $("reset").onclick = reset;
  $("next").onclick = () => {
    if (state!=="between") return;
    state = "again";
    show("next",false);
    label("firstLabel","Report "+reportName(current.reports.length));
    label("secondLabel","Report "+reportName(current.reports.length+1));
    $("first").value = display(current.reports.at(-1));
    $("second").value = display(current.reports.at(-2));
    $("fault").checked = false;
    disabled("fault",current.loss);
    label("faultLabel",current.loss ? "ACK fault already used" : "Hide the first ACK of this pair");
    disabled("payload",false);
    label("status","The last report is repeated below. Keep it to test a new USB toggle with identical bytes, or enter new data.");
    $("first").focus({preventScroll:true});
  };
  $("send").onsubmit = event => {
    event.preventDefault();
    if (state!=="ready" && state!=="again") return;
    const action = state==="ready" ? "send" : "more";
    const reports = ["first","second"].map(k=>clean($(k).value));
    if (reports[0]===reports[1] || !reports.every(r=>/^[a-f0-9]{16}$/.test(r))) {
      label("error","Choose two different reports with 16 hex digits each.");
      show("error",true);
      return;
    }
    show("error",false);
    state = "sending";
    $("send").className="sending";
    disabled("payload",true);
    show("track",true);
    $("progress").value=0;
    label("status","Sending and checking reports…");
    worker.postMessage({action,reports,loss:$("fault").checked});
  };
  new ResizeObserver(()=>{ if (frame) plot(); }).observe($("wave"));
  reset();
})();
