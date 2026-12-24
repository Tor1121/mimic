// SPDX-License-Identifier: Apache-2.0
// Two independent replay_top instances and a third model of the host port.
// Each half reads the other chip's previous pin state.
const taughtBus = (() => {
  "use strict";
  function ensure(ok, why) {if (!ok) throw new Error(why);}
  const hex = b=>b.toString(16).padStart(2,"0").toUpperCase();
  const standard = [9,1,15,2,5,3,14,12,4,8,11,7,6,13,10,7,7,1];
  function bytes(text) {
    ensure(/^(?:[a-f0-9]{2}){1,3}$/i.test(text), "Enter one, two or three whole bytes in hex.");
    return text.match(/../g).map(x=>parseInt(x,16));
  }
  function plan(inputs, mode, message=null, line=2, order=standard) {
    ensure(["clean","key","lesson","missing-clock","jumper","new"].includes(mode), "Unknown case");
    ensure(Number.isInteger(line) && line>=0 && line<4, "Line out of range");
    const book = mode==="new" ? inputs.alternate : inputs.samples;
    ensure(book.length===15, "Short book");
    const patterns = book.map((value,i)=>{
      const lane=i===6?line:i%4;
      const data=bytes(i===6 && message!==null?message:value);
      const command=0xa6+16*lane;
      const bits=Array.from({length:8},(_,n)=>(command>>(7-n))&1);
      for (const b of data) bits.push(b>>4,b&15);
      const row=Array(31).fill(0);
      let pos=1+i%2;
      for (const nibble of bits) {
        row[pos++]=nibble*2;
        row[pos++]=nibble*2+1;
      }
      const pins=row.slice();
      if (i===6) {
        if (mode==="lesson") {pins[17]^=2; pins[18]^=2;}
        if (mode==="missing-clock") pins[pos-1]^=1;
      }
      return {row,pins,lane,data};
    });
    const keys=order.slice();
    ensure(keys.length && keys.every(k=>Number.isInteger(k)&&k>=1&&k<=15), "Unknown key");
    if (mode==="key") {ensure(keys.includes(7), "Missing key 7"); keys[keys.indexOf(7)]=3;}
    const pads=new Uint16Array(1730+700*keys.length).fill(256);
    patterns.forEach(({row,pins},i)=>{
      const a=50+112*i;
      pads[a]|=64; pads[a+1]|=64;
      row.forEach((sample,j)=>{
        const t=a+2+3*j;
        pads.fill(256|(sample<<11),t,t+3);
        pads[t+1]=256|(pins[j]<<11);
      });
    });
    keys.forEach((k,q)=>pads.fill(384|((k+16)<<11),1730+700*q,1744+700*q));
    return {keys,patterns,pads,mode};
  }

  // A live fault is triggered by the observed edges, not the expected
  // release time. The inverted DQ0 lasts exactly one complete nibble.
  function jumper(program) {
    let before=1, query=-1, pulses=0, remaining=0;
    const damaged=program.mode==="jumper" ? program.keys.indexOf(7) : -1;
    return sent=>{
      if ((before&1) && !(sent&1)) {query++; pulses=0;}
      if (query>=0 && !(sent&1)) {
        if ((sent&2) && !(before&2)) pulses++;
        if (query===damaged && !(sent&2) && (before&2) && pulses===8) remaining=6;
      }
      before=sent;
      if (remaining>0) {remaining--; return sent^4;}
      return sent;
    };
  }

  function receiver(port,write,quiet) {
    port.reset_port();
    const writes=[];
    let relative=-14;
    function clock(cable) {
      ensure(0<=cable && cable<=63,"Cable value");
      const event=port.receive(cable);
      ensure(!(event&0x60000),"Expected a write-only cable");
      if (event&65536) {
        const a=event>>8&127, byte=event&255;
        ensure(!(event&0x80000) && [0x26,0x36,0x46,0x56].includes(a),"Unexpected bus transfer");
        write(a,(byte*0x01010101)>>>0);
        writes.push([a,byte,relative]);
      } else quiet();
      relative++;
    }
    return {clock,writes};
  }

  function decode(out) {
    const frames=[];
    for (let lane=0;lane<4;lane++) {
      const level=t=>out[t]>>lane&1;
      for (let t=0;t<out.length;) {
        if (level(t)) {t++;continue;}
        ensure(t+40<=out.length && level(t+36)===1, "Incomplete UART frame");
        let byte=0;
        for (let b=0;b<10;b++) {
          const v=level(t+4*b);
          for (let j=1;j<4;j++) ensure(level(t+4*b+j)===v,"Short UART bit");
          if (b>0 && b<=8) byte|=v<<(b-1);
        }
        frames.push([t,lane,byte]);
        t+=40;
      }
    }
    return frames.sort((a,b)=>a[0]-b[0]);
  }
  function inspect(program,from,to,serial,writes) {
    const frames=decode(serial);
    const packets=[];
    let index=0;
    for (let t=0;t<to.length;t++) {
      if (to[t]&1) {ensure(to[t]===1,"Clock outside select");continue;}
      const start=t, rises=[];
      for (;t<to.length && !(to[t]&1);t++) {
        if (to[t]&2 && !(to[t-1]&2)) {
          for (let j=0;j<3;j++) ensure(to[t+j]===to[t] && to[t-3+j]===(to[t]^2),"Malformed SCK phase");
          rises.push(t);
        }
      }
      ensure(t<to.length && rises.length>=9 && rises.length<=14,"Transaction unfinished");
      const cmd=rises.slice(0,8).reduce((n,j)=>2*n+(to[j]>>2),0);
      const key=program.keys[packets.length];
      const spec=program.patterns[key-1];
      ensure(cmd===0xa6+16*spec.lane,"Unexpected FIFO");
      const bytes=[],sent=[];
      for (let n=9;n<rises.length;n+=2) {
        for (const [cable,store] of [[to,bytes],[from,sent]])
          store.push((cable[rises[n-1]]>>2)*16+(cable[rises[n]]>>2));
      }
      const before=spec.data.slice();
      if (program.mode==="lesson" && key===7) before[0]^=16;
      if (program.mode==="missing-clock" && key===7) before.pop();
      const wanted=before.slice();
      if (program.mode==="jumper" && packets.length===program.keys.indexOf(7)) wanted[0]^=16;
      ensure(String(before)===String(sent) && String(wanted)===String(bytes),"Different lesson");
      ensure((rises.length%2===1)===(program.mode==="missing-clock" && key===7),"Unexpected partial byte");
      const output=frames.filter(e=>e[0]>=start && e[0]<t);
      ensure(output.length===bytes.length,"Dropped byte");
      let free=start;
      output.forEach(([at,lane,b],j)=>{
        ensure(writes[index++]?.[2]===rises[9+j*2]+4,"Wrong FIFO write clock");
        ensure(b===bytes[j] && lane===spec.lane,"Wrong serial output");
        ensure(at===Math.max(free,rises[9+j*2]+7),"Wrong UART start");
        free=at+40;
      });
      ensure(free<=t,"Select too short");
      packets.push({key,start,stop:t,cmd,rises,bytes,sent,output,lane:spec.lane});
    }
    ensure(packets.length===program.keys.length,"Wrong transaction count");
    ensure(packets.reduce((n,p)=>n+p.output.length,0)===frames.length,"Stray UART output");
    ensure(writes.length===frames.length && writes.every(([a,b],j)=>
      a===0x26+16*frames[j][1] && b===frames[j][2]),"Different FIFO writes");
    return {frames,packets};
  }

  function run(api,fresh,port,setup,program) {
    const {pads}=program;
    const clocks=pads.length-14;
    const a=api.load(fresh(),setup.recorder,pads.length), b=api.load(fresh(),setup.uart,pads.length);
    const from=new Uint8Array(clocks), to=from.slice(), serial=from.slice();
    const cable=jumper(program);
    const device=receiver(port,(addr,data)=>b.tick(0,0,2,addr,data),()=>b.tick(0,0,0));
    for (let i=0;i<pads.length;i++) {
      const t=i-14;
      const sent=((a.pins&31)<<1)|(a.pins>>8&1);
      a.tick(pads[i]|(a.pins&31),0,0);
      ensure((a.pins>>>16)===31,"Unexpected player direction");
      if (t<0) device.clock(1);
      else {
        from[t]=sent;
        to[t]=cable(sent);
        device.clock(to[t]);
        serial[t]=b.pins>>12&15;
      }
      ensure(!(b.pins>>>16),"Speaker drove cable");
    }
    return {...inspect(program,from,to,serial,device.writes),from,to,serial,
            tapes:[a.capture(),b.capture()]};
  }
  return {plan,jumper,receiver,decode,inspect,run,hex};
})();
if (typeof module==="object") module.exports=taughtBus;
