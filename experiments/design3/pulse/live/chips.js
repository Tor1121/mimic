// SPDX-License-Identifier: Apache-2.0
// The programmer supplies SPI bytes. This is the only way in and out of the registers.
"use strict";
const chips = ((L) => {
  const {need,hex,unhex,period,strobe,parse} = L;
  const alloc = n => new Uint8Array(5*n);
  function clocks(commands,length) {
    const ui = new Uint8Array(length).fill(1);
    let end = 0;
    for (const [start,ticks,command] of commands) {
      const data = unhex(command);
      need(Number.isInteger(start) && start>=end && (ticks===8 || (ticks===6 && data[0]>=128)),
           "Invalid SPI schedule");
      let i = start;
      for (const value of data) {
        for (let k=7;k>=0;k--) {
          const bits = ((value>>k)&1)<<2;
          ui.fill(bits,i,i+ticks/2);
          ui.fill(bits+2,i+ticks/2,i+ticks);
          i+=ticks;
        }
      }
      end = i+2*ticks;
      need(end<=length,"Programming past end");
    }
    return ui;
  }
  function responses(tape,commands) {
    return commands.map(([start,ticks,command])=>{
      const rx = new Uint8Array(command.length/2);
      let i = start+ticks/2;
      for (let b=0;b<rx.length;b++) {
        for (let j=0;j<8;j++,i+=ticks) {
          need((tape[5*i]&3)===2 && !(tape[5*(i-1)]&3),"Missing SPI edge");
          rx[b] = (rx[b]<<1)|((tape[5*i+1]>>>3)&1);
        }
      }
      return hex(rx);
    });
  }
  class Board {
    constructor(module,drive) {
      this.device = new WebAssembly.Instance(module).exports;
      this.outputs = this.device.boot();
      need(!(this.outputs>>>16),"Drive during reset");
      this.drive = drive;
    }
    step(tape,t,ui,external) {
      const before = this.outputs, mask = before>>>16;
      need(this.drive ? !(mask&31) : !mask,"Pad contention");
      const bus = (external&~mask) | ((before>>>8)&mask);
      const next = this.device.pulse(ui,bus,bus), atEdge = this.device.previous();
      need(!((before^atEdge)&0xffff00),"Output changed before rising edge");
      const p = 5*t;
      tape[p]=ui;
      tape[p+1]=atEdge;
      tape[p+2]=bus;
      tape[p+3]=atEdge>>>8;
      tape[p+4]=mask;
      this.outputs = next;
      return bus;
    }
    setup(plan) {
      const tape = alloc(plan.start);
      const script = clocks(plan.commands,plan.start);
      for (let t=0;t<plan.start;t++) this.step(tape,t,script[t],this.drive ? 32 : 1);
      if (this.drive) need((this.outputs&16)!==0 && this.outputs>>>16===224,"Transmitter did not arm");
      return tape;
    }
  }
  function boot(model,plan,changed) {
    const circuit = new WebAssembly.Module(model);
    need(!WebAssembly.Module.imports(circuit).length,"Unexpected circuit imports");
    const tx = new Board(circuit,true);
    const selected = changed ? plan.altered : plan.tx;
    const txTape = tx.setup(selected);
    const rx = plan.rx ? new Board(circuit,false) : null;
    const rxTape = rx && rx.setup(plan.rx);
    return {tx,rx,txTape,rxTape,service:plan.service};
  }
  function send(pair,body) {
    const source = strobe(body);
    const tx = alloc(period), wave = new Uint8Array(period);
    const rx = pair.rx && alloc(period), ui = pair.rx && clocks(pair.service,period);
    need((pair.tx.outputs&16)!==0,"Not ready for input");
    for (let t=0;t<period;t++) {
      const drive = 32 | (t<source.length ? source[t] : 0);
      const bus = pair.tx.step(tx,t,1,drive);
      need(tx[t*5+4]===224,"Transmitter direction");
      wave[t] = (bus>>>5)&1;
      if (pair.rx) pair.rx.step(rx,t,ui[t],wave[t]);
    }
    need((pair.tx.outputs&16)!==0,"Transmitter did not rearm");
    const wire = parse(wave);
    if (pair.rx) need(wire.end<=pair.service[0][0],"Read before closing edge");
    return {tx,rx,wave,wire,replies:rx && responses(rx,pair.service)};
  }
  return {boot,send,clocks,responses};
})(typeof module==="undefined" ? line : require("./line.js"));
if (typeof module!=="undefined") module.exports = chips;
