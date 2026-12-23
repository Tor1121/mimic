// SPDX-License-Identifier: Apache-2.0
// Two package instances. The environment drives only SPI, reset, the digital
// network input and the USB connection. Clock time is in 1/96 ps ticks.
const bench = (S => {
  "use strict";
  const check = S.require, U = 1000000, NONE = -1;
  const unpack = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  async function decompress(input) {
    const stream = new Blob([unpack(input)]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function digest(data) {
    return S.hex(new Uint8Array(await crypto.subtle.digest("SHA-256",data)));
  }

  class Package {
    constructor(module, name, ui, limit, period, phase, flight) {
      this.name = name;
      this.rtl = new WebAssembly.Instance(module).exports;
      this.pins = this.rtl.boot();
      this.capture = new Uint8Array(limit*6);
      this.ui = ui;
      this.period = period;
      this.time = phase;
      this.flight = flight;
      this.count = 0;
      this.mid = 0;
      this.rise = false;
      this.level = this.sent = this.old = NONE;
      this.arrival = -1;
      check(!(this.pins>>>16), "Drive in reset");
    }
    read(peer) {
      // The bus is sampled before either edge at this instant. A transit
      // time shorter than one half-cycle needs just one prior transition.
      const remote = this.time>peer.arrival ? peer.sent : peer.old;
      check(this.level===NONE || remote===NONE, "Delayed USB contention");
      return this.level!==NONE ? this.level : remote!==NONE ? remote : 8;
    }
    edge(sample) {
      if (!this.rise) {
        this.mid = sample;
      } else {
        const i = this.count, t = 6*i, cs = i<this.ui.length ? this.ui[i] : 1;
        const next = this.rtl.pulse(cs,this.mid,sample);
        const raw = this.rtl.previous();
        check(!((this.pins^raw)&0xffff00), "Network drive changed between rising edges");
        const data = this.capture;
        data[t] = cs;
        data[t+1] = raw;
        data[t+2] = raw>>8;
        data[t+3] = raw>>16;
        data[t+4] = this.mid;
        data[t+5] = sample;
        const en = next>>>16;
        check(en===0 || en===12 || (this.name==="host" && (en===48 || en===60)),
              "Unexpected direction");
        this.pins = next;
        this.level = en&12 ? (next>>8)&12 : NONE;
        this.count = i+1;
      }
      this.rise = !this.rise;
      this.time += this.period;
    }
    send(t, hide) {
      const next = hide ? NONE : this.level;
      if (this.sent!==next) {
        check(t>this.arrival, "Too many transitions in flight");
        this.arrival = t+this.flight;
        this.old = this.sent;
        this.sent = next;
      }
    }
  }

  function advance(host, device, stop, progress, fault=false, rx=null) {
    let pending = false, hiding = false, hidden = null, drove = -1, index = 0;
    const start = device.count;
    while (device.count<stop) {
      const t = Math.min(host.time,device.time);
      const h = host.time===t, d = device.time===t;
      const hSample = h ? host.read(device) : 0;
      const dSample = d ? device.read(host) | (rx ? rx[index++] : 0) : 0;
      if (h) host.edge(hSample);
      if (d) device.edge(dSample);
      check(host.level===NONE || device.level===NONE, "USB contention");
      // One deliberate fault on the path *to the device*, after the
      // first long device transmission. The host still sees its own ACK.
      if (fault) {
        if (device.level!==NONE && drove<0) drove = device.count;
        if (device.level===NONE && drove>=0) {
          if (device.count-drove>300 && !hidden) pending = true;
          drove = -1;
        }
        if (pending && host.level!==NONE) {
          hiding = true;
          hidden = [host.count];
          pending = false;
        }
        if (hiding && host.level===NONE) {
          hiding = false;
          hidden.push(host.count);
        }
      }
      host.send(t,hiding);
      device.send(t,false);
      if (d && !device.rise && (device.count%16384===0 || device.count===stop)) {
        progress(host.count,device.count,(device.count-start)/(stop-start));
      }
    }
    check(device.count===stop && host.count*6<=host.capture.length &&
          !device.rise && (!rx || index===rx.length), "Wrong number of clocks");
    check(fault ? hidden && hidden.length===2 : !hidden, "ACK mask");
    return hidden;
  }

  async function start(model, setup, mode, ps, progress=()=>{}) {
    check((mode==="slower" || mode==="faster") && (ps===5000 || ps===0), "Clock or delay");
    const plan = setup[mode], cfg = plan.config;
    const [module,h,d] = await Promise.all([WebAssembly.compile(model),
      decompress(cfg.host),decompress(cfg.device)]);
    check(!WebAssembly.Module.imports(module).length, "Unexpected circuit import");
    check(h.length===cfg.host_cut && d.length===cfg.armed, "Bad SPI stream");
    const host = new Package(module,"host",h,cfg.host_cycles,U,0,96*ps);
    const device = new Package(module,"device",d,cfg.device_cycles,U+cfg.offset,cfg.phase,96*ps);
    advance(host,device,cfg.armed,progress);
    check(host.count===cfg.host_cut, "Wrong controller cutoff");
    const prefix = {};
    for (const p of [host,device]) {
      prefix[p.name] = await digest(p.capture.subarray(0,p.count*6));
      check(prefix[p.name]===plan.prefix[ps][p.name], p.name+" boot differs from reference");
    }
    const jitter = setup.jitter.map(unpack);
    let used = false;
    return {prefix, run(reports,loss,tick=()=>{}) {
      check(!used && typeof loss==="boolean", "Reset before the next pair");
      const {rx,details} = S.inputs(cfg,reports,jitter);
      used = true;
      const hidden = advance(host,device,cfg.device_cycles,tick,loss,rx);
      check(host.count===cfg.host_cycles, "Host clock count");
      return {host:host.capture,device:device.capture,details,hidden,rx};
    }};
  }
  return {digest,unpack,decompress,start};
})(typeof module==="undefined" ? signals : require("./signals.js"));
if (typeof module!=="undefined") module.exports = bench;
