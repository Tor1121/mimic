// SPDX-License-Identifier: Apache-2.0
const teachUi=(()=>{
  let result, seen=false, running=false, selected=0, upload, arm;
  let first=0, pitch=1, start=0, visible=0;
  const digit=n=>n.toString(16).toUpperCase();
  const fields=["teachTable","teachKeys","teachPhase","teachRun","teachNow","teachNext","teachReset","teachSwap"];
  const say=(msg,error=false)=>{
    set("teachNote",msg);
    el("teachNote").classList.toggle("error",error);
  };
  function timing(){
    const {fair:a,fixed:b,lesson}=result;
    const w=width("teachTiming"),small=w<480,lead=small?69:100;
    const min=a.request-116, end=Math.max(a.ready[1]+24,a.request+225);
    const x=t=>lead+(t-min)*(w-lead-10)/(end-min);
    let s="";
    for (const [i,t] of [a.request,...a.ready].entries()){
      s+=line(x(t),19,x(t),126,i?grid:gold);
      s+=text(x(t),12,t,i?green:gold,"middle",small?10:11);
    }
    function wave(name,y,run,bit,colour) {
      let d="";
      for(let t=min;t<end;t++){
        const v=y-((run.pins[t]&bit)?12:0);
        if(!d)d="M"+x(t)+" "+v;
        d+="V"+v+"H"+x(t+1);
      }
      s+=text(1,y-2,name,colour,"start",small?10:12);
      s+='<path d="'+d+'" fill="none" stroke="'+colour+'" stroke-width="1.8"/>';
    }
    wave(small?"Reloads":"SM0 + SM1",37,b,4,blue);
    wave(small?"Fixed 2,3":"Fixed · 2,3",63,b,3,blue);
    wave(small?"Fair 2":"Fair · SM2",92,a,1,green);
    wave(small?"Fair 3":"Fair · SM3",118,a,2,green);
    s+=line(0,72,w,72,"#355154");
    s+=text(x(a.request),139,"Request",gold,"middle",11);
    s+=text(x(a.ready[1]),139,"Ready",green,"end",11);
    svg("teachTiming",w,147,s);
    set("teachMark","Request at "+a.request);
    for(const [id,phase] of [["teachNow",161],["teachNext",162]])
      el(id).setAttribute("aria-pressed",String(lesson.phase===phase));
  }
  function pipe(){
    const {fair,lesson:{first:base,keys}}=result;
    const w=width("teachPipe"),small=w<480;
    start=small?44:78;
    visible=Math.min(Math.floor((w-start-4)/(small?24:32)),keys.length+3);
    visible=Math.max(4,visible);
    first=clamp(selected-Math.floor((visible-4)/2),0,keys.length+3-visible);
    pitch=(w-start-4)/visible;
    const x=i=>start+pitch*(i-first+.5);
    let s=text(0,35,small?"Key":"Key in",green)+text(0,93,small?"Out":"Reply",blue);
    s+=line(x(selected),45,x(selected),52,gold,2);
    s+=line(x(selected),52,x(selected+3),67,gold,2);
    s+=line(x(selected+3),67,x(selected+3),75,gold,2);
    for(let i=first;i<first+visible;i++){
      s+=text(x(i),11,base+i,"#bad0cf","middle",small?9:11);
      for(const [j,y,data,c] of [[i,18,keys,green],[i-3,76,fair.replies,blue]]){
        const active=j===selected;
        const val=data[j];
        s+=rect(x(i)-pitch/2+1,y,pitch-2,26,active?c:grid,4,active?gold:"none");
        s+=text(x(i),y+18,val===undefined?"·":digit(val),active?paper:c,"middle",15);
      }
    }
    svg("teachPipe",w,108,s);
    set("teachClock","CLK "+fmt(base+selected)+" → "+fmt(base+selected+3));
    el("teachCursor").value=selected;
    el("teachBack").disabled=selected===0;
    el("teachForward").disabled=selected===keys.length-1;
  }
  function inspect(key){
    const {fair:a}=result;
    select("teachMap",key-1);
    const pc=2*key,value=a.code[pc]&15;
    set("teachDecode","Key "+digit(key)+" selects address "+pc+". Word 0x"+digit(a.code[pc])+
      " executes SET PINS, "+value+". The next MOV PC, PINS selects another key.");
  }
  function refresh(){
    if(!result || el("teach").hidden)return;
    timing();pipe();
  }
  function move(t){
    const {lesson, fair}=result;
    selected=clamp(Math.round(t),0,lesson.keys.length-1);
    inspect(lesson.keys[selected]);
    set("teachExplain","Key "+digit(lesson.keys[selected])+" produced "+digit(fair.replies[selected])+
        ". Both chips wrote identical instructions to SRAM. Only the fair circuit loaded them under this traffic. Its ready pins rose at "+
        fair.ready[0]+" and "+fair.ready[1]+", exactly 99 clocks apart.");
    pipe();
  }
  function display(){
    const {lesson, fair}=result;
    el("teachResult").hidden=false;
    el("teachResult").classList.remove("previous");
    el("teachFixed").disabled=el("teachFair").disabled=false;
    set("teachWait",(fair.ready[1]-1-fair.request)+" clocks");
    set("teachMatch","32 / 32 words");
    const holder=el("teachMap");
    holder.replaceChildren();
    for(let k=1;k<=15;k++){
      const word=fair.code[2*k], title=document.createElement("button");
      title.textContent=digit(k)+"→"+digit(word&15);
      const label=document.createElement("span");
      label.textContent=digit(word);
      title.append(label);
      title.onclick=()=>{
        const i=lesson.keys.indexOf(k);
        if(i!==-1)move(i);else inspect(k);
      };
      holder.append(title);
    }
    el("teachCursor").max=lesson.keys.length-1;
    timing();move(0);
    say(liveLab.variant+" · "+fmt(lesson.keys.length)+" replies checked · "+fmt(lesson.levels.length)+
        " clocks without a host access · Both instruction memories matched the generated program.");
  }
  function reset(){
    for(const id of fields.slice(0,3))el(id).value=el(id).defaultValue;
  }
  function prepare(){
    arm=taughtPins.prepare(pinLab,liveLab.freshCore,upload);
  }
  async function run(){
    if(running)return;
    running=true;
    fields.forEach(id=>el(id).disabled=true);
    say("Preparing both chips with blank replies…");
    if(!(await liveLab.ready)){
      say("This browser cannot simulate the circuit. The other tabs have recordings.",true);
      running=false;
      return;
    }
    setTimeout(async()=>{
      try {
        if(!upload)upload=await liveLab.expand("@@TEACH_SETUP@@");
        if(!arm)prepare();
        const get=id=>el(id).value.replace(/\s+/g,"");
        const lesson=taughtPins.lessons(get("teachTable"),get("teachKeys"),el("teachPhase").valueAsNumber);
        const attempt=arm;
        arm=null;
        result=attempt(lesson);
        display();
        prepare();
      } catch(e){
        say(e.message,true);
        if(result)el("teachResult").classList.add("previous");
      } finally {
        fields.forEach(id=>el(id).disabled=false);
        running=false;
      }
    },0);
  }
  for(const id of fields.slice(0,3))el(id).oninput=()=>{
    el("teachResult").classList.add("previous");
    el("teachFixed").disabled=el("teachFair").disabled=true;
    say("Values changed. Teach and test to capture the new sequence.");
  };
  el("teachForm").onsubmit=e=>{e.preventDefault();run()};
  on("teachReset",()=>{reset();run()});
  on("teachSwap",()=>{const e=el("teachTable");e.value=[...e.value].reverse().join("");run()});
  on("teachNow",()=>{el("teachPhase").value=161;run()});
  on("teachNext",()=>{el("teachPhase").value=162;run()});
  on("teachBack",()=>move(selected-1));
  on("teachForward",()=>move(selected+1));
  el("teachCursor").oninput=e=>move(Number(e.target.value));
  el("teachPipe").onclick=e=>{
    const r=el("teachPipe").getBoundingClientRect();
    const column=first+clamp(Math.floor((e.clientX-r.left-start)/pitch),0,visible-1);
    move(column-(e.clientY-r.top>60?3:0));
  };
  for(const mode of ["Fair","Fixed"])on("teach"+mode,()=>{
    liveLab.download("mimic-teach-"+mode.toLowerCase()+".bin",result[mode.toLowerCase()].tape);
  });
  return {refresh,open(){if(seen)refresh();else{seen=true;run()}}};
})();
