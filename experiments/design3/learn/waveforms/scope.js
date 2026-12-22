// SPDX-License-Identifier: Apache-2.0
const pairUi=(()=>{
  const data=@@PAIR_DATA@@;
  const hex=taughtBus.hex;
  const format=values=>values.length?values.map(hex).join(" "):"—";
  const controls=["pairHex","pairChange","pairLane","pairRun","pairReset"];
  const saves=["pairA","pairB","pairCSV"];
  const buttons=Array.from(el("pairTrips").querySelectorAll("button"));
  const describe={
    clean:"The two ends of the link agree. Each received byte appears as ten bits on the selected output.",
    lesson:"The first data bit on DQ0 changed while the chip was learning. The same error returns on every trip.",
    jumper:"Only the first transfer has a flipped DQ0. The recording stays intact, so the next two trips recover.",
    "missing-clock":"The recording lost its last rising edge. A half byte reaches the receiver, which waits for a complete byte before sending."
  };
  let io, result, port, mode, requested, current=0, busy=false, seen=false;
  function say(msg,error=false){
    set("pairNote",msg);
    el("pairNote").classList.toggle("error",error);
  }
  function trace(buf,bit,start,stop,x,y,c){
    let d="";
    for(let t=start;t<stop;t++){
      const h=y-((buf[t]>>bit)&1)*15;
      d+=(d?" V":"M"+x(t)+" ")+h+" H"+x(t+1);
    }
    return '<path fill="none" stroke="'+c+'" stroke-width="1.65" stroke-linejoin="round" d="'+d+'"/>';
  }
  function chart(p){
    const w=width("pairBus"), small=w<475, pad=small?51:80;
    const {from,to,serial}=result;
    const first=p.rises[0]-5, last=(p.output.at(-1)?.[0]??p.rises.at(-1))+43;
    const x=t=>pad+(t-first)*(w-pad-5)/(last-first);
    const split=p.rises[8]-3;
    let s=rect(x(first),18,x(split)-x(first),126,"#173539",3);
    s+=text(x(first)+1,12,small?"Cmd":"Command",green);
    s+=text(x(split)+2,12,small?"Data":"Quad data",gold);
    for (const t of p.rises) s+=line(x(t),18,x(t),145,grid,1);
    for (let i=first;i<last;i++){
      if (from[i]!==to[i]) s+=rect(x(i),50,x(i+1)-x(i)+.4,61,"#604628");
    }
    const rows=[["SCK",to,1,green],["DQ0 out",from,2,green],["DQ0 in",to,2,gold],["UART "+p.lane,serial,p.lane,blue]];
    rows.forEach(([name,buf,bit,c],i)=>{
      const y=42+i*32;
      s+=text(0,y-4,name,c,"start",small?10:12)+trace(buf,bit,first,last,x,y,c);
    });
    s+=text(pad,160,"CLK "+first)+text(w-5,160,last-1,"#bad0cf","end");
    svg("pairBus",w,167,s);
    set("pairIndex","Trip "+(current+1)+" / 3");
    set("pairWire","UART "+p.lane+" · low bit first");
    serialChart(p);
  }
  function serialChart(p){
    const w=width("pairBytes"), pad=w<380?30:53;
    const dx=(w-pad-3)/10;
    let s="";
    const names=["S","0","1","2","3","4","5","6","7","P"];
    names.forEach((label,i)=>{s+=text(pad+(i+.5)*dx,12,label,"#bad0cf","middle")});
    p.output.forEach(([t,lane,byte],j)=>{
      const y=21+j*29;
      s+=text(0,y+16,hex(byte),blue,"start",13);
      for(let i=0;i<10;i++){
        const bit=(result.serial[t+4*i]>>lane)&1;
        const pos=pad+dx*i;
        s+=rect(pos,y,dx-2,23,i===0||i===9?"#624620":bit?blue:grid,3);
        s+=text(pos+dx*.5-1,y+16,bit,bit&&i!==9?paper:"#fff","middle",13);
      }
    });
    if(!p.output.length) s=text(2,20,"Idle high · no whole byte",blue);
    svg("pairBytes",w,Math.max(34,22+29*p.output.length),s);
  }
  function select(i){
    current=i;
    const p=result.packets[i];
    buttons.forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
    Array.from(el("pairRows").children).forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
    const first=p.output[0];
    const when=first?"The first start bit follows the first complete byte by "+
       (first[0]-p.rises[9])+" clocks.":"No complete byte arrived.";
    set("pairDetail","Input "+format(requested)+". Sent "+format(p.sent)+". Received "+format(p.bytes)+
        ". "+when+" Each frame has a start (S), eight data bits and a stop (P).");
    chart(p);
  }
  function display(){
    el("pairResult").hidden=false;
    el("pairResult").classList.remove("previous");
    set("pairCmd",hex(result.packets[0].cmd));
    set("pairTotal",result.frames.length);
    const ok=result.packets.every(p=>String(p.bytes)===String(requested));
    set("pairBadge",ok?"Match":"Changed");
    el("pairBadge").classList.toggle("changed",!ok);
    set("pairStory",describe[mode]);
    el("pairRows").replaceChildren(...result.packets.map((p,i)=>{
      const b=document.createElement("button"), caption=document.createElement("span");
      const output=document.createElement("b");
      caption.textContent="Trip "+(i+1)+" · UART "+p.lane;
      output.textContent=format(p.output.map(f=>f[2]));
      b.append(caption,output);
      b.onclick=()=>select(i);
      return b;
    }));
    select(0);
    say(liveLab.variant+" · "+fmt(result.from.length)+" clocks after connection. The traces show the first bit of each four-bit transfer on DQ0.");
  }
  async function start(){
    if(busy)return;
    busy=true;
    controls.concat(saves).forEach(k=>el(k).disabled=true);
    say("Recording, sending and checking both chips…");
    try{
      if(!(await liveLab.ready))throw new Error("The embedded simulator is unavailable in this browser.");
      if(!port){
        const unpack=name=>liveLab.expand(data[name].blob);
        const module=await WebAssembly.compile(await unpack("spi"));
        if(WebAssembly.Module.imports(module).length)throw new Error("Unexpected SPI dependency");
        io={recorder:await unpack("recorder"),uart:await unpack("uart")};
        port=module;
      }
      // Paint the status before entering the synchronous clock loop.
      await new Promise(done=>setTimeout(done,0));
      const nextMode=el("pairChange").value;
      const program=taughtBus.plan(data,nextMode,el("pairHex").value.replace(/\s/g,""),
                                  el("pairLane").selectedIndex,[7,7,7]);
      const rx=new WebAssembly.Instance(port).exports;
      result=taughtBus.run(pinLab,liveLab.freshCore,rx,io,program);
      mode=nextMode;
      requested=program.patterns[6].data;
      display();
      saves.forEach(k=>el(k).disabled=false);
    }catch(e){
      say(e.message,true);
      if(result)el("pairResult").classList.add("previous");
    }finally{
      controls.forEach(k=>el(k).disabled=false);
      busy=false;
    }
  }
  buttons.forEach((b,i)=>b.onclick=()=>select(i));
  el("pairForm").onsubmit=e=>{e.preventDefault();start()};
  for(const id of controls.slice(0,3))el(id).oninput=()=>{
    if(result)el("pairResult").classList.add("previous");
    saves.forEach(k=>el(k).disabled=true);
    say("Values changed. Teach and send to test the new transaction.");
  };
  on("pairReset",()=>{el("pairForm").reset();start()});
  for(const [i,id] of ["pairA","pairB"].entries())
    on(id,()=>liveLab.download("mimic-link-"+(i?"receiver":"sender")+".bin",result.tapes[i]));
  on("pairCSV",()=>{
    let csv="clk,sender_cs_sck_dq,receiver_cs_sck_dq,uart_mask\n";
    for(let i=0;i<result.from.length;i++)csv+=[i,result.from[i],result.to[i],result.serial[i]].join(",")+"\n";
    liveLab.download("mimic-link.csv",csv);
  });
  function refresh(){if(result)chart(result.packets[current])}
  return {refresh,open(){if(seen)refresh();else {seen=true;start()}}};
})();

const lessonView=(()=>{
  let cable=false, original;
  function refresh(){(cable?pairUi:teachUi).refresh()}
  function open(){
    if(original===undefined)original=el("notes").textContent;
    el("notes").textContent=cable?
      "Two independent cores and the receiving SPI port run at 48 MHz. The simulator loads both cores at the register bus. After upload, the six wires are the only connection. A sampled wire value appears at the receiver on the next rising edge. In the CSV, bits 0 and 1 are chip select and clock, bits 2 through 5 are DQ0 through DQ3 and each UART uses its numbered bit. The two binary files replay the individual cores. See experiments/design3/learn/waveforms.":original;
    el("teachReplies").hidden=cable;
    el("pairShell").hidden=!cable;
    for(const [i,b] of [el("teachSimple"),el("teachCable")].entries())
      b.setAttribute("aria-pressed",String(i===Number(cable)));
    (cable?pairUi:teachUi).open();
  }
  on("teachSimple",()=>{cable=false;open()});
  on("teachCable",()=>{cable=true;open()});
  return {open,refresh};
})();
