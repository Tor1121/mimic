// SPDX-License-Identifier: Apache-2.0
// Decode only pin recordings. All start and end positions below are local
// pre-rising sample numbers, with exclusive ends. Convert for display last.
const reader = (S => {
  "use strict";
  const {hex,crc,bytes,checksum,ethernet,require:check} = S;
  const U = 1000000;
  function usb(line) {
    const k = line.indexOf(1), stop = line.length-12;
    check(k>=0 && k<stop && (stop-k)%4===0 && line.slice(0,k).every(s=>s===2) &&
          line.slice(stop,stop+8).every(s=>!s) && line.slice(-4).every(s=>s===2),"USB framing");
    const bits = [];
    let prev = 2, ones = 0;
    for (let i=k; i<stop; i+=4) {
      const level = line[i];
      check((level===1 || level===2) && line.slice(i,i+4).every(s=>s===level),"USB bit width");
      const bit = Number(prev===level);
      if (ones===6) check(!bit,"USB stuffing");
      else bits.push(bit);
      ones = bit ? ones+1 : 0;
      prev = level;
    }
    const raw = bytes(bits);
    const kind = ({0xa5:"SOF",0x2d:"SETUP",0xe1:"OUT",0x69:"IN",0x4b:"DATA1",
                   0xc3:"DATA0",0xd2:"ACK",0x5a:"NAK"})[raw[1]];
    check(ones<6 && raw[0]===128 && kind,"USB PID or sync");
    let value = null;
    if (kind==="NAK" || kind==="ACK") check(raw.length===2,"USB handshake");
    else if (kind.startsWith("DATA")) {
      check(raw.length>=4 && raw.length<=12 &&
            crc(bits.slice(16,-16),0xa001,65535)===raw.at(-2)+256*raw.at(-1),"USB CRC16");
      value = hex(raw.slice(2,-2));
    } else {
      check(raw.length===4 && crc(bits.slice(16,27),0x14,31)===(raw[3]>>3),"USB CRC5");
      value = (raw[2]+256*raw[3])&2047;
    }
    return {k,kind,value,hex:hex(raw)};
  }
  function network(line) {
    check(line.length===3088 && line[0]===0 && line.at(-1)===0,"Ethernet length");
    const start = i => 1+Math.floor((i*12+2)/5), bits = [];
    for (let i=0; i<1280; ++i) {
      const a = start(i), level = line[a];
      check((level===1 || level===2) && line.slice(a,start(i+1)).every(s=>s===level),
            "Ethernet half bit");
      if (i&1) {
        check((level^line[a-1])===3,"Manchester transition");
        bits.push(level&1);
      }
    }
    check(line.slice(start(1280),-1).every(s=>s===1),"Ethernet end pulse");
    const data = bytes(bits), frame = data.slice(8), ip = frame.slice(14,34), udp = frame.slice(34,-4);
    check(hex(data.slice(0,8))==="55555555555555d5","Ethernet preamble");
    check(ethernet(frame)===0x2144df1c,"Ethernet FCS");
    check(hex(frame.slice(0,14))==="0200000000020200000000010800","MAC addresses");
    check(ip[0]===69 && ip[2]===0 && ip[3]===54 && ip[9]===17 && checksum(ip)===0,"IPv4 checksum");
    check(hex(udp.slice(0,6))==="b798bb800022" && (udp[6] || udp[7]) &&
          checksum([...ip.slice(12),0,17,0,34,...udp])===0,"UDP checksum");
    const tail = udp.slice(18);
    check(hex(udp.slice(8,18))==="01084d494d4943010b01" &&
          tail.every((v,i)=>(v^tail[i^4])===255),"Ethernet marker or payload");
    return {hex:hex(frame),fcs:hex(frame.slice(-4)),report:hex([...tail.slice(0,4),...tail.slice(8,12)]),
            ip:hex(ip.slice(10,12)),udp:hex(udp.slice(6,8))};
  }
  function inspect(waves, cfg, reports, lost, ps) {
    const h = waves.host, d = waves.device, zero = cfg.host_idle-10;
    const history = waves.groups || [{reports,loss:lost,hidden:waves.hidden,details:waves.details}];
    check(history.length>=1 && history.length<=3 && history.filter(g=>g.loss).length<=1,
          "Unexpected group history");
    const fresh = history.flatMap(g=>g.reports);
    const faults = history.filter(g=>g.loss).length;
    check(history.at(-1).reports.join()===reports.join() && history.at(-1).loss===lost,
          "Wrong current group");
    check(h.length===cfg.host_cycles*6 && d.length===cfg.device_cycles*6,"Short trace");
    const step = (device,k) => device ? cfg.phase + (2*k-1)*(U+cfg.offset) : (2*k-1)*U;
    const units = (device,k) => (step(device,k)+U)/(2*U);
    const packets = [], frames = [];
    function scan(data,device,mask) {
      const net = mask===48;
      let start = -1;
      for (let i=0,j=0; j<data.length; j+=6,i++) {
        if (data[j+3]&mask) {
          if (start<0) start = i;
        } else if (start>=0) {
          const line = new Uint8Array(i-start);
          for (let n=start; n<i; n++) line[n-start] = (data[n*6+2] & mask)>>(net ? 4 : 2);
          if (net) frames.push({start,end:i,...network(line)});
          else if (line.length>1024) {
            check(!device && start===zero+2 && line.length===528005 && line[0]===2 && line[1]===2 &&
                  line.subarray(2,-4).every(v=>!v) && line.slice(-4).every(v=>v===2),"USB reset");
          } else {
            const p = usb(line);
            packets.push({...p,device,start,end:i,k:start+p.k,at:units(device,start+p.k),
                          off:units(device,i),time:step(device,start+p.k)});
          }
          start = -1;
        }
      }
      check(start<0,"Drive at end of capture");
    }
    scan(h,false,12);
    scan(d,true,12);
    scan(h,false,48);
    packets.sort((a,b)=>a.time-b.time);
    const gaps = [], flight = ps*96;
    for (let i=0;i<packets.length;i++) {
      const p = packets[i];
      if (p.kind==="SOF") check(!p.device && p.k===zero+(12+p.value)*48000+12,"USB frame clock");
      if (!i) continue;
      const prev = packets[i-1], gap = p.time-step(prev.device,prev.end-4);
      const delay = p.device===prev.device ? 0 : flight;
      check(gap-delay>=16*U, "Short interpacket gap");
      if (p.device || p.kind==="ACK") {
        check(prev.device!==p.device && gap+delay<=60*U,"Slow USB response");
        gaps.push((gap-delay)/(2*U),(gap+delay)/(2*U));
      }
    }
    check(packets.length===62+23*history.length+faults && frames.length===fresh.length,
          "Unexpected packet count");
    check(packets[61].kind==="ACK" && packets[61].off<cfg.host_cut,"USB setup incomplete");
    let n = 62;
    const take = (device,kind,value=null) => {
      const p = packets[n++];
      check(p && p.device===device && p.kind===kind && p.value===value,"Unexpected USB packet "+n);
      return p;
    };
    const polls = [], acks = [];
    for (const [group,g] of history.entries()) {
      check(g.reports.length===2 && (g.loss || g.hidden===null),"Unexpected lost ACK");
      for (const toggle of [null,null,null,0,g.loss ? 0 : null,1,null]) {
        const sof = 17+polls.length, retry = toggle===0 && polls.length%7===4;
        const id = toggle===null ? null : 2*group+toggle;
        take(false,"SOF",sof);
        const token = take(false,"IN",139);
        const reply = id===null ? take(true,"NAK") : take(true,"DATA"+toggle,fresh[id]);
        const ack = id===null ? null : take(false,"ACK");
        const dropped = g.loss && toggle===0 && !retry;
        if (dropped) {
          check(g.hidden && g.hidden[0]===ack.start && g.hidden[1]===ack.end,"Wrong ACK lost");
        }
        if (ack && !retry) acks.push(ack);
        polls.push({sof,token,reply,ack,id,retry,dropped});
      }
    }
    check(n===packets.length && acks.length===frames.length,"Extra USB transactions");
    frames.forEach((f,i) => {
      const ack = acks[i];
      check(f.report===fresh[i] && ack.k<f.start && f.start<ack.end && ack.end<f.end,
            "Wrong payload or no overlap");
      f.overlap = ack.end-f.start;
      f.visible = f.overlap-5;
      f.ack = ack;
      // Preserve the actual host pad levels and directions for the scope.
      f.origin = ack.start-4;
      f.scope = [];
      for (let k=f.origin;k<ack.end+19;k++) {
        const out = h[6*k+2], oe = h[6*k+3];
        f.scope.push([oe&12 ? (out>>2)&3 : -1,oe&48 ? (out>>4)&3 : -1]);
      }
    });
    return {frames,packets,polls,zero,inputs:history.flatMap(g=>g.details),
            gaps:[Math.min(...gaps),Math.max(...gaps)]};
  }
  return {inspect,usb,network};
})(typeof module==="undefined" ? signals : require("./signals.js"));
if (typeof module!=="undefined") module.exports = reader;
