// SPDX-License-Identifier: Apache-2.0
// The second core gets the actual resolved wires, with no frame, trigger,
// cursor, data bytes or expected values supplied through its register bus.
const signalScope = (() => {
  "use strict";
  function requireThat(value, what) { if (!value) throw new Error(what); }
  function physical(index) {
    const group = index >> 5 & 31;
    return ((group ^ (group >> 1)) << 5) | (index & 31);
  }
  function read(b, four) {
    function get(a) { return b.tick(2,0,12,a); }
    function send(a,d) { b.tick(2,0,2,a,d); }
    function idle() { b.tick(2,0,0); }
    const flags = get(4);
    requireThat(four ? (flags & 224) === 224 : flags === 7, "Still recording");
    send(0,0);
    for (let i=0; i<16; ++i) idle();
    send(31,0);
    requireThat(get(2) === 0x02000000, "FIFO stall or overflow");
    const y = get(58);
    const cursor = four ? Array.from({length:1024},(_,i)=>physical(i)).indexOf(y&1023) : 1023-y;
    requireThat(cursor >= 0 && cursor < 1024 && (four ? (y&1024) : !(cursor&1)), "Invalid cursor");
    send(27,0);
    idle();
    const words = Array.from({length:1024},()=>{
      const w=get(28);idle();
      requireThat(w<=65535, "Bad memory reply");
      return w;
    });
    const raw=[];
    for (let i=cursor; i<cursor+1024; i+=four?1:2) {
      if (four) {
        const w=words[physical(i)];
        for(let k=12; k>=0; k-=4) raw.push(w>>k&15);
      } else {
        const late=words[i&1023], early=words[(i+1)&1023];
        requireThat(late>>15 === (early&1) && !(early>>15), "Bad split between words");
        for(const w of [early,late]) for(let k=12; k>=0; k-=3) raw.push(w>>k&7);
      }
    }
    return {cursor,raw:Uint8Array.from(raw)};
  }

  // Recover all three packets from the recording alone.
  function packets(api, samples) {
    const line=Array.from(samples,s=>s&3);
    function packet(offset, owner, kind) {
      const k=line.indexOf(1,offset), stop=line.indexOf(0,k)+8;
      requireThat(k>offset && line.slice(offset,k).every(v=>v===2) && stop>k,"Missing USB "+kind);
      const item=api.usb(line.slice(k,stop+4),k,owner);
      requireThat(item.packet===kind,"USB "+kind);
      return {k,stop,bytes:item.bytes};
    }
    const token=packet(0,"host","IN");
    const data=packet(token.stop,"peer","DATA0");
    const ack=packet(data.stop,"host","ACK");
    requireThat(line.slice(ack.stop).every(x=>x===2) && data.k-token.stop>=8 &&
                ack.k-data.stop>=8 && ack.k-data.stop<=30, "USB turnaround");
    return {token,data,ack,bytes:data.bytes.slice(2,18)};
  }

  function frame(api, samples, four) {
    const plus=Array.from(samples,s=>s>>2&1);
    const start=plus.indexOf(1)-2;
    const edge=i=>start+Math.floor((i*12+2)/5);
    const stop=edge(1152), release=edge(1158);
    requireThat(start>0 && release<samples.length,"Incomplete frame");
    let differential=-1;
    if (four) {
      differential=samples.findIndex((s,i)=>{
        const pair=s>>2;
        return i<start || i>=release ? pair!==0 : pair!==1 && pair!==2;
      });
    }
    const bytes=Array(72).fill(0);
    for(let h=0;h<1158;h++) {
      const a=edge(h), b=edge(h+1), bit=plus[a];
      requireThat(plus.slice(a,b).every(v=>v===bit), "Bad Manchester cell width");
      if(h>=1152) requireThat(bit===1,"Bad end pulse");
      else if(h&1) {
        requireThat(plus[a-1]!==bit,"Missing Manchester transition");
        bytes[h>>4] |= bit << (h>>1&7);
      }
    }
    requireThat(plus.slice(release).every(v=>!v) &&
                api.hex(bytes.slice(0,8))==="55555555555555d5","Bad preamble or release");
    const mac=bytes.slice(8), ip=bytes.slice(22,42), udp=bytes.slice(42,-4);
    const fcs=api.crc32(mac)===0x2144df1c;
    const checksum=!api.sum(ip) && (udp[6] || udp[7]) &&
                   !api.sum([...ip.slice(12),0,17,0,udp.length,...udp]);
    const report=api.hex([...udp.slice(10,14),...udp.slice(18,22)]);
    const problem=differential>=0?"pair":!fcs?"fcs":!checksum?"checksum":null;
    if (!problem) {
      requireThat(api.hex(mac.slice(0,14))==="0200000000020200000000010800" &&
                  api.hex(ip.slice(0,10))==="4500002e000040004011" &&
                  api.hex(ip.slice(12))==="c0000201c0000202" &&
                  api.hex(udp.slice(0,6))==="b798bb80001a" &&
                  api.hex(udp.slice(8,10))==="0108","Frame headers");
      const tail = udp.slice(-16);
      requireThat(tail.every((v,i)=>(v^tail[i^4])===255),"Payload complements");
    }
    return {start,stop,release,body:edge(52*16),differential,problem,report,fcs,
            checksum:Boolean(checksum),check:api.hex(bytes.slice(-4))};
  }

  function decode(api,raw) {
    const four=raw.length===4096;
    requireThat((four||raw.length===5120) && raw.every(s=>s<(four?16:8)), "Probe width");
    const usb=packets(api,raw), net=frame(api,raw,four);
    requireThat(net.problem || usb.bytes===net.report,"Report mismatch");
    return {usb,net,overlap:Math.max(0,Math.min(net.stop,usb.ack.stop)-Math.max(net.start,usb.ack.k))};
  }

  function run(lab, fresh, setup, input) {
    const {message,delay,fault,width} = input;
    requireThat(/^[a-fA-F0-9]{16}$/.test(message),"Enter eight bytes in hex.");
    requireThat([3,4].includes(width) && ["clean","negative","coherent"].includes(fault),"Select probes and fault.");
    requireThat(Number.isInteger(delay) && delay>=5160 && delay<=65535,"Wait 5,160 to 65,535 clocks.");
    const four=width===4, api=lab.probes, idle=delay+14, length=idle+4032;
    const a=lab.load(fresh(),setup.sender,length);
    const b=lab.load(fresh(),four?setup.four:setup.three,length+2100,true);
    const seen=new Uint8Array(length);
    // Both uploads finish before the payload is put on any wire.
    const reply=api.device(message.match(/../g).map(w=>parseInt(w,16)));
    let request=[], due=-1, ethernet=-1, changed=[];
    for (let i=0; i<length; i++) {
      const t=i-idle, out=a.pins&255, oe=a.pins>>>16;
      const us=oe>>2&3, net=oe>>4&3;
      requireThat(!(oe&~60) && !(us%3) && !(net%3) &&
                  (b.pins>>>16)===(four?240:0), "Unexpected pin direction");
      if (due<0) {
        if (us) request.push(out>>2&3);
        else if (request.length) {
          requireThat(api.usb(request,t-request.length,"host").packet==="IN","Missing token");
          due=t+10;
        }
      }
      const active=due>=0 && t>=due && t<due+reply.length;
      requireThat(!active || !us,"USB contention");
      const line=us ? out>>2&3 : active ? reply[t-due] : 2;
      if (net && ethernet<0) ethernet=t+1;
      let wire=line|((oe&out&48)>>2);
      // Disturb only the cable to the second chip, never the sender.
      if (ethernet>=0 && fault!=="clean") {
        const k=t-ethernet-Math.floor((52*8*24+2)/5);
        if(k>=0 && k<(fault==="negative"?1:5)) {
          wire ^= fault==="negative"?8:12;
          changed.push(t);
        }
      }
      const feedback=four ? ((b.pins>>4&31)<<11) | (b.pins&240) : 0;
      seen[i]=wire&(four?15:7);
      a.tick((line<<2) | Number(t>=0 && t<4),0,0);
      b.tick(seen[i]|feedback,0,0);
    }
    const {cursor,raw}=read(b,four);
    const record=decode(api,raw);
    const start=7-record.usb.token.k;
    requireThat(record.usb.bytes===message.toLowerCase() && start+idle>=0 &&
                raw.every((v,i)=>v===seen[start+idle+i]),"Mismatch with recorded wires");
    return {...record,cursor,start,raw,changed:changed.map(i=>i-start),
            sender:a.capture(),recorder:b.capture()};
  }
  return {run,decode,physical};
})();
if(typeof module==="object") module.exports=signalScope;
