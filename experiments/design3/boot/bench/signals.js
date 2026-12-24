// SPDX-License-Identifier: Apache-2.0
// All packet and sample generation is outside the two digital circuits.
const signals = (() => {
  "use strict";
  const require = (condition, reason) => { if (!condition) throw new Error(reason); };
  const hex = data => Array.from(data, x => x.toString(16).padStart(2,"0")).join("");
  function parse(text) {
    require(/^[a-f0-9]{16}$/i.test(text), "Each report needs 16 hex digits.");
    return text.match(/../g).map(b => parseInt(b, 16));
  }
  const be = v => [v>>8 & 255, v & 255];
  const bits = octets => octets.flatMap(v => Array.from({length:8}, (_,i) => (v>>i)&1));
  function bytes(input) {
    require(input.length%8 === 0, "Partial byte");
    const out = Array(input.length/8).fill(0);
    input.forEach((b,i) => { out[i>>3] |= b << (i&7); });
    return out;
  }
  function checksum(data) {
    require(!(data.length & 1), "Checksum width");
    let v = 0;
    for (let i=0; i<data.length; i+=2) v += 256*data[i] + data[i+1];
    while (v>65535) v = (v & 65535) + (v>>>16);
    return v^65535;
  }
  function crc(stream, poly, mask) {
    let c = mask;
    for (const v of stream) c = (c>>>1) ^ ((v^c)&1 ? poly : 0);
    return (c^mask)>>>0;
  }
  const ethernet = frame => crc(bits(frame),0xedb88320,0xffffffff);

  // Source MAC 02:00:00:00:00:02 and port 48000. Damage the UDP
  // payload before appending the FCS, so Ethernet still accepts it.
  function datagram(report, index) {
    const addr = [192,0,2,2,192,0,2,1];
    const id = [0x6ce7,0x94ba,0xb2a3][index];
    const ip = [69,0,0,46,...be(id),64,0,64,17,0,0,...addr];
    ip.splice(10,2,...be(checksum(ip)));
    const body = [...be(48000),...be(47000),0,26,0,0,77,73,77,73,67,45,82,88,1,8,...report];
    body.splice(6,2,...be(checksum([...addr,0,17,0,26,...body]) || 65535));
    if (index===0) body[19] ^= 1;
    require((checksum([...addr,0,17,0,26,...body]) !== 0)===(index===0), "UDP stimulus");
    const wire = [2,0,0,0,0,1,2,0,0,0,0,2,8,0,...ip,...body];
    const fcs = ethernet(wire);
    const raw = [...wire,...[0,8,16,24].map(k => (fcs>>>k)&255)];
    require(ethernet(raw)===0x2144df1c, "Input FCS");
    return raw;
  }

  // Same external 10 Mbit/s source as bridge.py. The jitter is a
  // sequence of independent draws, consumed only on a transition.
  function sliced(frame, index, jitter) {
    const sequence = bits([...Array(7).fill(85),213,...frame]);
    const period = 100/(1+[-100,100,-100][index]*1e-6);
    const view = new DataView(jitter.buffer, jitter.byteOffset, jitter.byteLength);
    const samples = new Uint8Array(6000);
    let draw = 0, pos = 0, level = 0;
    const drive = (t, next) => {
      const ps = Math.round(t*1000);
      const until = Math.floor(ps/10417)+1;
      require(until>pos && until<samples.length, "Unresolvable network transition");
      if (level) samples.fill(64,pos,until);
      level = next;
      pos = until;
    };
    for (let i=0; i<2*sequence.length; i++) {
      const next = sequence[i>>1] ^ 1 ^ (i&1);
      if (level!==next) drive(504.7 + (i/2)*period + view.getFloat64(8*draw++,true),next);
    }
    const stop = 504.7+sequence.length*period;
    if (!level) drive(stop,1);
    drive(stop+3*period,0);
    return samples;
  }
  function inputs(cfg, reports, jitter) {
    require(reports.length===2 && reports[0].toLowerCase()!==reports[1].toLowerCase(),
            "Use two different reports.");
    const rx = new Uint8Array(2*(cfg.device_cycles-cfg.armed));
    const details = cfg.slots.map((start,index) => {
      const frame = datagram(parse(reports[index===2?1:0]),index);
      rx.set(sliced(frame,index,jitter[index]), 2*(start-cfg.armed));
      return {start,raw:hex(frame),report:hex(frame.slice(52,60)),udp:hex(frame.slice(40,42)),
              valid:index!==0};
    });
    return {rx,details};
  }
  return {require,hex,parse,be,bits,bytes,checksum,crc,ethernet,datagram,sliced,inputs};
})();
if (typeof module!=="undefined") module.exports = signals;
