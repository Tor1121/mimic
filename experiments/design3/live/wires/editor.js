// SPDX-License-Identifier: Apache-2.0
const benchUi = (() => {
  const source=@@WIRE_SOURCE@@;
  const example=()=>({a:source.send,b:source.answer,left:0xa6,right:null,n:256,bit:0,mode:"off",helper:source.force});
  let result=null, inputs, selected=6, zoom=0, low=0, high=256, shown=false, running=false;
  const dataIds=["codeA","codeB","wordA","wordB","benchMode","benchBit","benchLength"];
  const pad32=n=>n.toString(16).toUpperCase().padStart(8,"0");
  const pad16=n=>n.toString(16).toUpperCase().padStart(4,"0");
  const outputs=i=>result.trace[i].scan[selected][0];
  function say(msg,error=false) {
    set("benchMessage",msg);
    el("benchMessage").classList.toggle("error",error);
  }
  function word(id) {
    const value=el(id).value.trim();
    if(!value)return null;
    if(!/^[0-9a-f]{1,8}$/i.test(value)) throw new Error("Use one to eight hex digits for TX "+id.slice(-1)+".");
    return parseInt(value,16);
  }
  function read() {
    return {a:el("codeA").value,b:el("codeB").value,left:word("wordA"),right:word("wordB"),
            n:el("benchLength").valueAsNumber,mode:el("benchMode").value,bit:Number(el("benchBit").value),
            helper:source.force};
  }
  function reset() {
    const a=example();
    for(const [i,value] of [a.a,a.b,"A6","",a.mode,a.bit,a.n].entries()) el(dataIds[i]).value=value;
    set("benchForce",a.helper);
  }
  function plot() {
    if(!result || el("bench").hidden)return;
    const w=width("benchPlot"),small=w<460,left=small?55:94,x1=w-11,span=x1-left;
    low=zoom?clamp(selected-16,0,result.n-32):0;high=zoom?low+32:result.n;
    const pitch=span/(high-low);
    const x=t=>left+(t-low)*pitch;
    const rows=small?["A8→B0","A9→B1","A10→B2","B8→A0","B9→A1","B10→A2"]:
                     ["A8  →  B0","A9  →  B1","A10 →  B2","B8  →  A0","B9  →  A1","B10 →  A2"];
    let s=rect(x(selected),7,Math.max(2,pitch),189,"#fff3c31f",2);
    const steps=small?4:8;
    for(let i=0;i<=steps;i++) {
      const clock=low+Math.floor((high-low)*i/steps);
      const pos=x(clock);
      s+=line(pos,7,pos,196,grid);
      s+=text(pos,212,clock,"#a9c8c6",!i?"start":i===steps?"end":"middle",10);
    }
    for(let i=0;i<6;i++) {
      const row=i%3,top=12+i*30+(i>=3?7:0),color=row===2?gold:i<3?green:blue;
      const trace=result.trace[i<3?0:1].scan;
      s+=text(1,top+13,rows[i],color,"start",small?10:12);
      const level=t=>trace[t][0]>>row & 1;
      const y=bit=>top+(bit?0:16);
      let last=level(low),d="M"+left+" "+y(last);
      for(let t=low+1;t<high;t++){
        const bit=level(t);
        if(bit!==last){
          d+="H"+x(t)+"V"+y(bit);last=bit;
        }
      }
      d+="H"+x1;
      s+='<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="1.65" stroke-linejoin="round"/>';
    }
    s+=line(0,103,w,103,"#3a5657");
    s+=line(x(selected+.5),3,x(selected+.5),195,"white",1.35);
    svg("benchPlot",w,218,s);
  }
  function move(t=selected) {
    if(!result)return;
    selected=clamp(Math.round(t),0,result.n-1);
    el("benchClock").value=selected;
    el("benchBack").disabled=!selected;el("benchNext").disabled=selected===result.n-1;
    set("benchStamp","CLK "+fmt(selected)+" · "+(selected/48).toFixed(3)+" µs");
    set("benchLevels","A "+outputs(0).toString(2).padStart(3,"0")+" · B "+outputs(1).toString(2).padStart(3,"0")+"  (10…8)");
    for(const [i,name] of ["A","B"].entries()) {
      const pc=result.trace[i].scan[selected][1],word=result.plans[i].prog.words[pc];
      set("benchPC"+name.toLowerCase(),name+" · PC "+String(pc).padStart(2,"0")+" · "+
          (word===undefined?"0000 (padding)":pad16(word)));
    }
    plot();
  }
  function describe() {
    const [a,b]=result.quiet.map(r=>r.status.rx);
    const normal=inputs.a===source.send&&inputs.b===source.answer;
    if(inputs.left===null && normal)return "A is waiting at PULL. Enter a TX word and run again.";
    if(normal && inputs.mode.startsWith("mov-") && inputs.n>=200) {
      if(inputs.mode==="mov-release" && b.length && a.length)
        return "MOV tried to write zero. Its hidden enable bit was zero too, so the background sender took over. B got "+hex(b[0]>>>24)+" and returned "+hex(a[0]>>>24)+".";
      if(inputs.mode!=="mov-release" && !b.length && inputs.bit<7)
        return (inputs.mode==="mov-drive"?"The hidden bit enabled MOV.":"The E1 option was off, so MOV ignored the hidden bit.")+
          " SM1 holds the data line low. B waits for another pulse. Try MOV · enable bit 0.";
    }
    if(!a.length||!b.length)return "A queue is empty. Look for a WAIT or a blocking PULL, inspect the pin levels or increase the run length.";
    if(!normal)return "The received words and pin traces come from your programs. Both runs agreed with and without program-counter reads.";
    const bits=inputs.left & 255,got=b[0]>>>24;
    if(got!==bits)return "SM1 extended pulse "+inputs.bit+". B read "+hex(got)+" instead of "+hex(bits)+
      " and replied "+hex(a[0]>>>24)+". Select the same bit with output controls off to compare.";
    if(inputs.mode==="legacy")return "SM1 wrote once, then SM0 shortened the pulse on the next instruction. The marker on GPIO10 shows when SM1 ran.";
    if(inputs.mode==="sticky")return "Bit "+inputs.bit+" was already one. The forced level matched a long pulse, so B still received "+hex(got)+".";
    return "B saw "+hex(got)+" and returned "+hex(a[0]>>>24)+". Short pulses last 3 clocks and long ones last 9. Move the cursor or use the arrow buttons.";
  }
  function display() {
    el("benchScope").hidden=el("benchInspect").hidden=false;
    el("benchScope").classList.remove("previous");
    el("benchA").disabled=el("benchB").disabled=false;
    const details=[];
    for(const [i,name] of ["A","B"].entries()) {
      const {status}=result.quiet[i],image=result.plans[i].prog;
      const answers=status.rx.map(pad32);
      set(i?"benchAtB":"benchAtA",answers.join(" ")||"—");
      set("count"+name,image.words.length+" / 32 words");
      details.push(name+" · "+image.name+" · wrap "+image.wrap+" → "+image.wrapTarget,
                   image.words.map(pad16).join(" "),
                   "PC "+status.pc+"   X "+pad32(status.x)+"   Y "+pad32(status.y),
                   "IRQ "+pad32(status.irq)+"   FDEBUG "+pad32(status.debug)+"   FLEVEL "+pad32(status.level),"");
    }
    set("benchDump",details.join("\n"));
    set("benchDuration",(result.n/48).toFixed(3)+" µs");
    set("benchObservation",describe());
    set("benchForce",result.helper);
    el("benchClock").max=result.n-1;
    zoom=0;select("benchZoom",zoom);
    move(inputs.mode==="off"?6:6+inputs.bit*14);
    say(liveLab.variant+" · Two independent circuits · "+fmt(result.n)+" clocks with idle host buses · Counter reads matched in a second run.");
  }
  function clear() {
    result=null;
    el("benchScope").hidden=el("benchInspect").hidden=true;
    set("countA","");set("countB","");
  }
  async function simulate(scroll=false) {
    if(running)return;
    const ok=await liveLab.ready;
    if(!ok){
      say("This browser cannot run the local circuit. Use the recordings on the other tabs.",true);
      return;
    }
    running=true;
    for(const id of [...dataIds,"benchRun","benchAgain","benchExample"]) el(id).disabled=true;
    say("Assembling and running two copies of the chip…");
    setTimeout(()=>{
      let issue;
      try {
        inputs=read();
        result=twoEnds.run(pinLab,liveLab.freshCore,labAsm,inputs);
        display();
        if(scroll)el("benchMessage").scrollIntoView({block:"start"});
      } catch(e) {
        issue=e;
        clear();
        say(e.message,true);
      } finally {
        for(const id of [...dataIds,"benchRun","benchAgain","benchExample"]) el(id).disabled=false;
        running=false;
      }
      if(issue?.side) {
        const field=el("code"+issue.side);
        field.focus();
        if(issue.line) {
          const lines=field.value.split("\n"),n=issue.line-1;
          const a=lines.slice(0,n).reduce((s,l)=>s+l.length+1,0);
          field.setSelectionRange(a,a+(lines[n]?.length||0));
        }
        el("benchMessage").scrollIntoView({block:"start"});
      }
    },0);
  }
  for(const id of dataIds)el(id).oninput=()=>{
    if(result){
      el("benchScope").classList.add("previous");
      el("benchA").disabled=el("benchB").disabled=true;
      set("countA","");set("countB","");
    }
    set("benchForce",twoEnds.force(source.force,Number(el("benchBit").value),el("benchMode").value));
    say("Inputs changed. The previous capture is dimmed until you run the programs again.");
  };
  on("benchRun",()=>simulate());on("benchAgain",()=>simulate(true));
  on("benchExample",()=>{reset();simulate()});
  el("benchClock").oninput=e=>move(Number(e.target.value));
  on("benchBack",()=>move(selected-1));on("benchNext",()=>move(selected+1));
  group("benchZoom",i=>{zoom=i;select("benchZoom",i);move()});
  el("benchPlot").onclick=e=>{
    const r=el("benchPlot").getBoundingClientRect(),left=r.width<460?55:94;
    const x=clamp((e.clientX-r.left-left)/(r.width-left-11),0,1);
    move(Math.min(high-1,low+Math.floor(x*(high-low))));
  };
  on("benchSources",()=> {
    const parts=["codeA","codeB","benchForce"].map(id=>el(id).value??el(id).textContent);
    liveLab.download("programs.pio",parts.join("\n\n"));
  });
  for(const [i,name] of ["A","B"].entries())
    on("bench"+name,()=>{if(result)liveLab.download("mimic-"+name+".bin",result.quiet[i].tape)});
  reset();
  return {refresh:plot,open:()=>{
    if(shown)plot();else {shown=true;simulate();}
  }};
})();
