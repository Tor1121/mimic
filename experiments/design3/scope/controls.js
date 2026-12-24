// SPDX-License-Identifier: Apache-2.0
const scopeUi = (() => {
  const data=@@SCOPE_SETUP@@;
  const inputs=["scopeMessage","scopeWait","scopeWidth","scopeFault"];
  const downloads={scopeRaw:["samples","raw"],scopeA:["sender","bin"],scopeB:["recorder","bin"]};
  let setup, result, settings, focus=0, point=1, running=false, requested=false, plot;
  const status=(message,problem=false)=>{
    set("scopeNote",message);
    el("scopeNote").classList.toggle("error",problem);
  };
  const clock=(index)=>fmt(index+result.start);
  const pair=(val,bit)=>val>>bit&1;
  function cells(word,compare) {
    return word.match(/../g).map((x,i)=>{
      const other=compare && compare.slice(2*i,2*i+2)!==x;
      return '<b class="'+(other?"bad":compare?"inverse":"report")+'">'+x.toUpperCase()+'</b>';
    }).join("");
  }
  function decode() {
    const {usb,net,overlap,raw,cursor}=result;
    const {width,fault}=settings;
    const blind=width===3&&fault==="negative";
    set("scopeSamples",fmt(raw.length));
    set("scopeOverlap",fmt(overlap));
    set("scopeCursor",fmt(cursor));
    set("scopeDuration",(raw.length/48).toFixed(2)+" µs · "+width+" probes");
    set("scopeStatus",net.problem?"Rejected":blind?"Unseen":"Match");
    el("scopeStatus").classList.toggle("bad",Boolean(net.problem || blind));
    el("scopeUsb").innerHTML=cells(usb.bytes);
    el("scopeNet").innerHTML=cells(net.report,usb.bytes);
    set("scopeDetail",blind
      ?"TD− was disconnected from this recorder. The one-clock error is invisible. Switch to four probes and rerun."
      :net.problem==="pair"
      ?"The bytes and frame check still agree. The fourth probe found equal Ethernet levels at clock "+clock(net.differential)+"."
      :net.problem==="fcs"
      ?"One whole bit changed on both Ethernet wires. The pair still looks valid, but the first report byte changed and the checksums fail."
      :"The recorder recovered both copies from pin levels alone. The two programs received no report bytes during setup.");
    const checks=[
      ["USB checks","Pass",false],
      ["Ethernet pair",width===3?"1 wire only":net.differential>=0?"Error":"Pass",width===3||net.differential>=0],
      ["Frame check",net.fcs?net.check.toUpperCase():"Failed",!net.fcs],
      ["IP and UDP",net.checksum?"Pass":"Failed",!net.checksum]
    ];
    el("scopeChecks").innerHTML=checks.map(([label,value,bad])=>
      "<div><dt>"+label+'</dt><dd class="'+(bad?"bad":"")+'">'+value+"</dd></div>").join("");
    set("scopeStop",width===4
      ?"Four machines and five short feedback wires give a four-bit sample every clock. After the Ethernet burst, 16 low polls on TD+ stop the writes."
      :"Three machines pack ten samples in two words. Once TD+ has gone high, 16 consecutive low polls stop the writes without a host command.");
  }
  function update() {
    if (!result || el("capturePanel").hidden) return;
    const {usb,net,raw,start,overlap,changed}=result;
    const {width:bits}=settings;
    const w=width("scopeWaves"), thin=w<450, pad=thin?36:61, end=w-6;
    const windowSize=thin?58:110;
    const low=clamp(focus-Math.floor(windowSize*.45),0,raw.length-windowSize), high=low+windowSize;
    const pos=k=>pad+k*(end-pad)/raw.length;
    const x=k=>pad+(k-low)*(end-pad)/windowSize;
    plot={low,high,pad,end};
    let top="";
    for (const [name,y,c] of [["USB",22,green],[thin?"ETH":"Ethernet",45,blue]]) {
      top+=text(0,y+4,name,c,"start",thin?10:11)+rect(pad,y-5,end-pad,10,grid,2);
    }
    for (const m of [usb.token,usb.data,usb.ack]) top+=rect(pos(m.k),17,pos(m.stop)-pos(m.k),10,green,1);
    top+=rect(pos(net.start),40,pos(net.release)-pos(net.start),10,blue,1);
    const a=Math.max(usb.ack.k,net.start), b=Math.min(usb.ack.stop,net.stop);
    if (a<b) top+=rect(pos(a),17,pos(b)-pos(a),33,gold,1);
    top+=rect(pos(low),9,pos(high)-pos(low),49,"#ffffff12",3,"white");
    top+=text(pad,73,clock(0))+text(end,73,clock(raw.length-1),"#bad0cf","end");
    svg("scopeOverview",w,78,top);
    const base=31*bits+13;
    let parts=rect(pad,5,end-pad,base-6,"#132e32",3);
    const band=(left,right,color)=>{
      if (left<high && right>low) parts+=rect(x(Math.max(low,left)),5,
        x(Math.min(high,right))-x(Math.max(low,left)),base-6,color,1);
    };
    band(a,b,"#50482d");
    if (changed.length && (bits===4||settings.fault==="coherent"))
      band(changed[0],changed.at(-1)+1,"#873a2d");
    for(let i=low;i<high;i++) if((i+start)%10===0)
      parts+=line(x(i),6,x(i),base,grid,1);
    const lines=[["D−",0,green],["D+",1,green],["TD+",2,blue],["TD−",3,blue]];
    const states=[];
    lines.slice(0,bits).forEach(([name,bit,color],n)=>{
      const y=30+31*n;
      parts+=text(0,y-4,name,color,"start",12);
      let d="";
      for(let i=low;i<high;++i) {
        const v=y-pair(raw[i],bit)*16;
        d+=(i===low?"M"+x(i)+" ":" V")+v+" H"+x(i+1);
      }
      parts+='<path stroke="'+color+'" stroke-width="1.7" fill="none" stroke-linejoin="round" d="'+d+'"/>';
      states.push(name+" "+pair(raw[focus],bit));
    });
    const cx=x(focus+.5);
    parts+=line(cx,4,cx,base,"#fff",1.1);
    parts+=text(x(low),base+14,clock(low))+text(x(high),base+14,clock(high-1),"#bad0cf","end");
    svg("scopeWaves",w,base+20,parts);
    set("scopeWhen","Clock "+clock(focus));
    set("scopeLevels",states.join("  ·  "));
    el("scopePosition").value=String(focus);
    el("scopePosition").setAttribute("aria-valuetext","Clock "+clock(focus)+", "+states.join(", "));
    select("scopePicks",point);
    const stories=[
      "The device sends the report first. Chip 1 checks the USB packet before sending the bytes over Ethernet.",
      "Gold marks "+overlap+" clocks of overlap. The USB acknowledgement and the Ethernet preamble are on different pairs. Reception of the report has already finished.",
      settings.fault==="clean"?"The first report bit reaches the Ethernet pair at clock "+clock(net.body)+". Change the cable setting to disturb this bit."
        :settings.fault==="negative"&&bits===3?"The disturbance is on the missing wire. TD+ alone gives exactly the same samples as an intact cable."
        :"Red marks the cable change at the first report bit. Only the recorder sees the change. Chip 1 transmits the same waveform.",
      "The last data bit is followed by the high end pulse. A quiet interval on TD+ freezes the circular history, including the earlier USB transaction."
    ];
    set("scopeInsight",stories[point]||"The white line selects one sample. Clocks are relative to the request to start the exchange. Negative values are the quiet history captured before it.");
  }
  function pick(n) {
    if(!result) return;
    point=n;
    focus=[result.usb.data.k+44,result.net.start+25,result.net.body,result.net.stop][n];
    update();
  }
  function seek(to) {
    if(!result) return;
    focus=clamp(Math.floor(to),0,result.raw.length-1);
    point=-1;
    update();
  }
  function mark() {
    el("scopeResult").classList.add("previous");
    for(const key of Object.keys(downloads)) el(key).disabled=true;
  }
  async function run(event) {
    if(event) event.preventDefault();
    if (running) return;
    requested=true;
    running=true;
    const controls=[...inputs,"scopeRun","scopeReset"].map(el);
    const input={message:el("scopeMessage").value.replace(/\s/g,""),
      delay:el("scopeWait").valueAsNumber,width:Number(el("scopeWidth").value),fault:el("scopeFault").value};
    mark();
    status("Clocking both chips and reading back the recording…");
    controls.forEach(c=>c.disabled=true);
    try {
      await liveLab.ready;
      if(!setup) {
        const entries=await Promise.all(Object.entries(data).map(async ([k,v])=>[k,await liveLab.expand(v.data)]));
        setup=Object.fromEntries(entries);
      }
      await new Promise(resolve=>requestAnimationFrame(()=>setTimeout(resolve,0)));
      result=signalScope.run(pinLab,liveLab.freshCore,setup,input);
      settings=input;
      el("scopePosition").max=String(result.raw.length-1);
      el("scopeResult").hidden=false;
      el("scopeResult").classList.remove("previous");
      for(const key of Object.keys(downloads)) el(key).disabled=false;
      decode();
      pick(input.fault==="clean"?1:2);
      status(liveLab.variant+" · Waited "+fmt(input.delay)+" clocks. Captured "+fmt(-result.start)+" clocks before the request. Both chips ran without host transfers during the exchange.");
    } catch(e) {
      status(e.message || String(e),true);
    } finally {
      controls.forEach(c=>c.disabled=false);
      running=false;
    }
  }
  for (const name of inputs) el(name).addEventListener("input",()=>{
    mark();
    status("Settings changed. Run a new capture to update the recording.");
  });
  el("scopeForm").addEventListener("submit",run);
  on("scopeReset",()=>{el("scopeForm").reset();run();});
  group("scopePicks",pick);
  el("scopePosition").addEventListener("input",e=>seek(e.target.valueAsNumber));
  for (const id of ["scopeOverview","scopeWaves"]) on(id,e=>{
    if(!plot) return;
    const scale=el(id).getBoundingClientRect();
    const fraction=(e.clientX-scale.left-plot.pad)/(plot.end-plot.pad);
    if(id==="scopeOverview") seek(fraction*result.raw.length);
    else seek(plot.low+fraction*(plot.high-plot.low));
  });
  for(const [name,[key,ext]] of Object.entries(downloads)) on(name,()=>{
    const bytes=result[key==="samples"?"raw":key];
    const title=["mimic",key,settings.width,settings.fault,settings.message.toLowerCase()].join("-");
    liveLab.download(title+"."+ext,bytes);
  });
  return {open:()=>requested?update():run(),refresh:update};
})();
