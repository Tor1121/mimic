// SPDX-License-Identifier: Apache-2.0
// The only interface to the compiled design is its public replay port.
const pinLab = (() => {
  "use strict";
  function check(ok, message) {
    if (!ok) throw new Error(message);
  }
  const hex = values => Array.from(values, b => b.toString(16).padStart(2, "0")).join("");
  function parse(value) {
    check(/^[0-9a-fA-F]{16}$/.test(value), "Enter eight bytes as 16 hex digits.");
    return value.match(/../g).map(b => parseInt(b, 16));
  }
  const be16 = n => [n >>> 8 & 255, n & 255];
  const bits = data => data.flatMap(b => Array.from({length: 8}, (_, i) => b >> i & 1));
  function bytes(data) {
    check(data.length % 8 === 0, "Partial byte");
    const out = Array(data.length / 8).fill(0);
    data.forEach((b, i) => { out[i >> 3] |= b << (i & 7); });
    return out;
  }
  function crc(data, poly, mask) {
    let state = mask;
    for (const b of data) state = (state >>> 1) ^ ((state ^ b) & 1 ? poly : 0);
    return (state ^ mask) >>> 0;
  }
  const crc16 = data => crc(bits(data), 0xa001, 0xffff);
  const crc32 = data => crc(bits(data), 0xedb88320, 0xffffffff);
  function sum(data) {
    let total = 0;
    for (let i = 0; i < data.length; i += 2) total += data[i] * 256 + data[i + 1];
    while (total >= 65536) total = (total & 65535) + (total >>> 16);
    return total ^ 65535;
  }

  // The device inserts a transition after six ones, including at end of data.
  function device(payload, broken = false) {
    const raw = [0x80];
    if (payload) {
      const code = crc16(payload) ^ (broken ? 0x8000 : 0);
      raw.push(0xc3, ...payload, code & 255, code >>> 8);
    } else {
      raw.push(0xd2);
    }
    let pair = 2, ones = 0;
    const wave = [];
    function symbol(level) { wave.push(level, level, level, level); }
    for (const bit of bits(raw)) {
      if (!bit) pair ^= 3;
      symbol(pair);
      ones = bit ? ones + 1 : 0;
      if (ones === 6) {
        pair ^= 3;
        symbol(pair);
        ones = 0;
      }
    }
    symbol(0);
    symbol(0);
    symbol(2);
    return wave;
  }

  // Read driven USB from levels at all four sample times, including the final J.
  function usb(levels, start, source) {
    const lead = levels.indexOf(1), end = levels.length - 12;
    check(lead >= 0 && lead <= 4 && levels.slice(0, lead).every(p => p === 2), "USB lead");
    check((end - lead) % 4 === 0 && levels.slice(end, end+8).every(p => p === 0)
          && levels.slice(-4).every(p => p === 2), "USB end");
    let previous = 2, ones = 0;
    const data = [];
    for (let i = lead; i < end; i += 4) {
      const level = levels[i];
      check((level === 1 || level === 2) && levels.slice(i,i+4).every(p => p === level), "USB cell");
      const bit = Number(level === previous);
      if (ones === 6) check(!bit, "USB stuffing");
      else data.push(bit);
      ones = bit ? ones + 1 : 0;
      previous = level;
    }
    const raw = bytes(data);
    const name = ({0x69:"IN", 0xe1:"OUT", 0xd2:"ACK", 0xc3:"DATA0"})[raw[1]];
    check(ones < 6 && raw[0] === 0x80 && name, "USB sync or PID");
    let valid = true;
    if (name === "DATA0") {
      check(raw.length === 12, "USB report length");
      valid = crc16(raw.slice(2, -2)) === (raw[10] | raw[11] << 8);
    } else if (name === "ACK") {
      check(raw.length === 2, "ACK length");
    } else {
      check(raw.length === 4 && raw[2] === 0x8b && !(raw[3] & 7)
            && (raw[3] >>> 3) === crc(data.slice(16,27),0x14,31), "USB token");
    }
    check(valid || source === "peer", "Chip sent bad CRC");
    return {driver:source, packet:valid ? name : "damaged DATA", start, k:start+lead,
            stop:start+levels.length, bytes:valid ? hex(raw.slice(1)) : ""};
  }

  // Decode the differential network pins. At 48 MHz a half bit spans
  // 12/5 clocks. Validate every sample, including the positive end pulse.
  function transmit(levels) {
    check(levels[0] === 0 && levels.length === 3170, "TX length");
    const samples = [], boundary = j => 1 + Math.floor((j*12+2)/5);
    const n = 82*8;
    for (let j = 0; j < 2*n+6; j++) {
      const a = boundary(j), b = boundary(j+1), side = levels[a];
      check((side === 1 || side === 2) && levels.slice(a,b).every(p => p === side), "TX half bit");
      if (j >= 2*n) check(side === 1, "TX tail");
      else if (j & 1) {
        check((side ^ levels[a-1]) === 3, "Manchester transition");
        samples.push(side & 1);
      }
    }
    const raw = bytes(samples);
    check(levels.slice(boundary(2*n+6)).every(p => !p) && hex(raw.slice(0,8)) === "55555555555555d5",
          "TX preamble or release");
    return raw.slice(8);
  }

  // Independent application peer. A 64-byte response occupies 72 bytes on
  // the wire. Deliberate UDP damage is applied before computing Ethernet FCS.
  function reply(payload, bad) {
    const addr = [192,0,2,2,192,0,2,1];
    const header = [0x45,0,0,46,0,0,64,0,64,17];
    const ports = [...be16(48000), ...be16(47000), 0,26];
    const app = [1,8];
    for (const base of [0,4]) {
      const part = payload.slice(base,base+4);
      app.push(...part, ...part.map(b => 255-b));
    }
    const ip = sum([...header, 0,0, ...addr]);
    const udp = sum([...addr, 0,17,0,26, ...ports, 0,0, ...app]) || 65535;
    const body = [2,0,0,0,0,1, 2,0,0,0,0,2, 8,0, ...header,...be16(ip),...addr,
                  ...ports,...be16(udp),...app];
    if (bad) body[40] ^= 1;
    const code = crc32(body);
    return [...body, ...[0,8,16,24].map(n => code >>> n & 255)];
  }
  function datagram(raw, back, broken = false) {
    check(raw.length === (back ? 64 : 74) && crc32(raw) === 0x2144df1c, "FCS or frame size");
    const origin = back ? 2 : 1, target = 3-origin;
    check(hex(raw.slice(0,14)) === hex([2,0,0,0,0,target, 2,0,0,0,0,origin, 8,0]), "MAC header");
    const ip = raw.slice(14,34), udp = raw.slice(34,-4);
    check(!sum(ip) && hex(ip.slice(0,10)) === hex([69,0,0,20+udp.length,0,0,64,0,64,17])
          && hex(ip.slice(12)) === hex([192,0,2,origin,192,0,2,target]), "IPv4 header");
    check(hex(udp.slice(0,6)) === hex([...be16(46000+1000*origin), ...be16(46000+1000*target), 0,udp.length]),
          "UDP header");
    check((udp[6] || udp[7]) && Boolean(sum([...ip.slice(12),0,17,0,udp.length,...udp])) === broken,
          "UDP checksum");
    const tail = udp.slice(-16);
    check(hex(udp.slice(8,-16)) === (back ? "0108" : "010854580413ad49fbec52b6")
          && tail.every((b,i) => (b ^ tail[i ^ 4]) === 255), "Payload format");
    return [...tail.slice(0,4), ...tail.slice(8,12)];
  }

  // Digitise an independent +100 ppm sender at both edges. The receiver
  // starts 4.7 ns after its selected launch. No random jitter in live mode.
  function receive(frame, start) {
    const data = bits([...Array(7).fill(0x55),0xd5,...frame]);
    const half = 500/48, period = 100/1.0001;
    const stop = start + Math.ceil((4.7 + data.length * period)*48/1000);
    const line = [];
    for (let i = -1; i < 2*(stop - start + 16); i++) {
      const cell = (i*half - 4.7)/period;
      let value = 0;
      if (cell >= 0 && cell < data.length)
        value = data[Math.floor(cell)] ^ (Math.floor(cell*2) % 2 === 0 ? 1 : 0);
      else if (cell >= data.length && cell < data.length+3) value = 1;
      line.push(value);
    }
    for (let j = 0; j < data.length; j++) {
      const tap = p => line[1+Math.round((4.7+(j+p)*period)/half)];
      check(tap(.25) !== tap(.75) && tap(.75) === data[j], "Reply sampling");
    }
    return {line, rx:{start, stop, bytes:hex(frame)}};
  }

  // The load contains no service clocks, reports, replies or test outcomes.
  // Build a new, independently replayable 16-byte record for every new clock.
  function load(core, setup, extra, variable=false) {
    check((setup.length > 0 || variable) && setup.length % 16 === 0, "Setup length");
    const tape = new Uint8Array(setup.length + extra*16);
    tape.set(setup);
    const view = new DataView(tape.buffer);
    let pins = core.boot(), pos = 0;
    function tick(pads, mid, flags=1, addr=0, data=0) {
      const arming = pos < setup.length;
      pins = core.tick(pads,mid,flags,addr,data);
      const read = flags & 8 ? core.readback() >>> 0 : 0;
      if (arming) {
        check(pins === (view.getUint16(pos+10,true) | tape[pos+12] << 16), "Setup outputs at "+(pos/16));
        if (flags & 8) check(read === data, "Setup read at "+(pos/16));
      } else {
        view.setUint16(pos,pads,true);
        view.setUint16(pos+2,mid,true);
        tape[pos+4] = flags;
        tape[pos+5] = addr;
        view.setUint32(pos+6,flags & 8 ? read : data,true);
        view.setUint16(pos+10,pins & 65535,true);
        tape[pos+12] = pins >>> 16;
      }
      pos += 16;
      return read;
    }
    while (pos < setup.length)
      tick(view.getUint16(pos,true),view.getUint16(pos+2,true),tape[pos+4],tape[pos+5],view.getUint32(pos+6,true));
    return {tick, get pins(){return pins;}, capture(){
      if (variable) return tape.slice(0,pos);
      check(pos === tape.length,"Incomplete recording");
      return tape;
    }};
  }
  function arm(core, setup) {
    const clocks = 10240;
    const chip = load(core,setup,clocks+3);
    let ready = true;
    return (input, answer, fault = null) => {
      const query = parse(input);
      let response = answer === null ? null : parse(answer);
      check([null,"usb_crc","udp","no_ack"].includes(fault), "Unknown test");
      check(ready, "Run requires a fresh upload");
      ready = false;
      const packets = [], overlap = [], bus = [], pair = [], net = [];
      let tx = null, rx = null, line, sent = 0;
      function schedule(at, wave) {
        const p = usb(wave,at,"peer");
        check(p.packet === (sent === 1 ? (fault === "usb_crc" ? "damaged DATA" : "DATA0") : "ACK"),
              "Invalid peripheral packet");
        packets.push(p);
        wave.forEach((v,i) => { bus[at+i] = v; });
      }
      function finishPacket(t) {
        const p = usb(pair,t-pair.length,"chip");
        pair.length = 0;
        check(p.packet === ["IN","ACK","OUT","DATA0"][sent++], "USB packet order");
        if (p.packet === "ACK" || p.packet === "DATA0") {
          const gap = p.k - packets.at(-1).stop + 4;
          check(gap >= 8 && gap <= 30, "Turnaround time");
        }
        packets.push(p);
        if (p.packet === "IN") schedule(t+14,device(query,fault === "usb_crc"));
        if (p.packet === "OUT") check(rx && p.start > rx.stop && fault !== "udp", "Early USB OUT");
        if (p.packet === "DATA0") {
          check(p.bytes.slice(2,18) === hex(response), "Wrong USB reply");
          if (fault !== "no_ack") schedule(t+14,device(null));
        }
      }
      function finishNetwork(t) {
        check(tx === null, "Unexpected Ethernet burst");
        const frame = transmit(net);
        const observed = datagram(frame,false);
        check(hex(observed) === hex(query), "Wrong Ethernet payload");
        tx = {start:t-net.length, stop:t, bytes:hex(frame)};
        net.length = 0;
        // A user can provide an independent word. The default response
        // depends strictly on the decoded Ethernet pins, never on query.
        if (response === null) response = observed.reverse().map(b => b ^ 0xa5);
        const wire = reply(response,fault === "udp");
        check(hex(datagram(wire,true,fault === "udp")) === hex(response), "Reply payload");
        ({rx,line} = receive(wire,t+510));
      }
      for (let t=0; t < clocks; t++) {
        const out = chip.pins & 65535, oe = chip.pins >>> 16;
        check(oe === 0 || oe === 12 || oe === 48 || oe === 60, "Unpaired pins at "+t);
        if (oe & 12) {
          check(bus[t] === undefined, "USB contention at "+t);
          pair.push(out >> 2 & 3);
        } else if (pair.length) finishPacket(t);
        if (oe & 48) net.push(out >> 4 & 3);
        else if (net.length) finishNetwork(t);
        if (oe === 60) {
          if (!overlap.length || overlap.at(-1)[1] !== t) overlap.push([t,t]);
          overlap.at(-1)[1]++;
        }
        const dp = oe & 12 ? out & 12 : (bus[t] ?? 2) << 2;
        const pads = dp | (out & oe & 48) | Number(t < 4);
        const i = rx && 2*(t-rx.start);
        const active = rx && i >= 0 && i+1 < line.length;
        chip.tick(pads | (active ? line[i+1] << 6 : 0),pads | (active ? line[i] << 6 : 0));
      }
      const [irq,flevel,pending] = [4,3,29].map(a => chip.tick(8,0,12,a));
      const completed = Boolean(irq & 2);
      check(!net.length && !pair.length && packets.length === ({usb_crc:2,udp:3,no_ack:5}[fault] ?? 6),
            "Missing or unexpected packet");
      check((tx !== null) === (fault !== "usb_crc") && (!tx ? !overlap.length :
            overlap.length === 1 && overlap[0][0] === tx.start && overlap[0][1] === packets[2].stop),
            "Unexpected overlap");
      check(!pending && completed === !fault && Boolean(irq & 64) === Boolean(fault)
            && (!completed || !flevel), "Unexpected final status");
      const record = {name:"live", request:hex(query),reply:response && hex(response),fault,clocks,
                      usb:packets,tx,rx,overlap,completed,irq,flevel,pending,auto:answer === null};
      return {record,tape:chip.capture()};
    };
  }
  function instantiate(module) {
    check(WebAssembly.Module.imports(module).length === 0, "Runtime must be isolated");
    const core = new WebAssembly.Instance(module).exports;
    return core;
  }
  // SM0 and SM1 request new pages at every opportunity. Drive a fresh
  // warning into SM3. The two mode words are the only differences in setup.
  function warning(core, original, config, rise, fair, layers, poll=true) {
    check(Number.isInteger(rise) && rise >= 10 && rise <= 300, "Select a clock from 10 to 300");
    const setup = original.slice();
    check(setup.length === config.size && setup[config.layers] === 0 && setup[config.fair] === 0,
          "Warning setup");
    setup[config.fair] = Number(fair);
    setup[config.layers] = Number(layers);
    const n = 2500, chip = load(core,setup,n), samples = new Uint8Array(3*n);
    const starts = [];
    let previous = 0;
    for (let t=0;t<n;t++) {
      const number = 1 + 5*t%14;
      const input = number*2 + Number((t >= rise && t < 657) || (t >= 1287 && t < 1993)) + (t>=1200?32:0);
      const mask = poll ? chip.tick(input,0,12,29) : chip.tick(input,0,0);
      const out = chip.pins >> 8 & 255;
      if ((out & 64) && !(previous & 64)) starts.push(t);
      check(mask <= 15, "Unexpected busy mask");
      samples.set([input,out,mask],3*t);
      previous = out;
    }
    const request = rise+4, release = starts.length ? starts[0]-1 : null;
    check(starts.length === (fair ? 2 : 0), "Warning count");
    if (fair) check(release-request >= 99 && release-request <= 397, "Service bound");
    if (poll) {
      const busy = t => Boolean(samples[3*t+2] & 8);
      check(!busy(request) && busy(request+1), "SM3 request");
      for (let t=request+1; t <= (release ?? n-1); t++) check(busy(t), "Early release");
      if (fair) check(!busy(release+1), "SM3 still busy");
    }
    // Separately compare every displayed digit and the release clock.
    for (let t=0; t<n; t++) {
      let want = t < 2 ? 0 : samples[3*(t-2)] >> 1 & 15;
      let high = false;
      for (let j=0; j<starts.length; j++) {
        const first = starts[j], stop = j === 0 ? 660 : 1996;
        if (first <= t && t < stop) {
          high = true;
          if (layers || t === first || t === first+3) want = t < first+3 ? 15 : j === 0 ? 10 : 5;
        } else if (t === stop && !layers) want = 0;
      }
      check((samples[3*t+1] & 79) === (want | (high?64:0)), "Display at "+t);
    }
    return {request,release,starts,samples,tape:chip.capture()};
  }
  return {instantiate, load, arm, warning, probes:{device,usb,hex,crc32,sum}};
})();
if (typeof module === "object") module.exports = pinLab;
