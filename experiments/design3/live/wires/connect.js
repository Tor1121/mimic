// SPDX-License-Identifier: Apache-2.0
// Compile and load two programs. The only connection is through output pins.
// No pre-recorded inputs, model of instruction execution or expected traces.
const twoEnds = (() => {
  "use strict";
  function requireThat(ok,message) { if(!ok) throw new Error(message); }
  const idle=0x100;   // idle host chip-select
  const movMode = mode => ["mov-old","mov-release","mov-drive"].includes(mode);
  function force(base, bit, mode="off") {
    requireThat(Number.isInteger(bit) && bit>=0 && bit<=7,"Choose bit 0 through 7");
    if (movMode(mode)) {
      // Keep the visible data zero. Only the hidden enable changes.
      const tx=mode==="mov-drive"?11:3;
      requireThat(base.includes("    out pins, 2 side 0"),"Missing SM1 release");
      base="; TX "+tx+" · OUT shifts two bits, then MOV tests OSR bit 1.\n"+
        base.slice(base.indexOf(".program")).replace("    out pins, 2 side 0","    mov pins, osr side 0");
    }
    if (!bit) return base;
    return base.replace("    nop side 0 [3]",
      "    set x, "+(bit-1)+" side 0\nagain:\n    jmp x-- again side 0 [13]\n    nop side 0 [2]");
  }
  function make(src, value, active, helper, asm) {
    const prog = asm.assemble(src);
    requireThat(prog.sideCount <= 2 && !prog.sidePindirs,
                "The three wires allow up to two side-set bits for levels.");
    requireThat(value === null || (Number.isInteger(value) && value>=0 && value<=0xffffffff),
                "Use a 32-bit unsigned TX word.");
    const writes = [];
    function write(addr, data) { writes.push([addr,data>>>0]); }
    write(0x6a,active==="sticky"||active==="mov-old"?1:movMode(active)?0x41:0);
    function install(i,program,tx) {
      const mask = 1 << i, reg=0x20+16*i;
      const side = program.sideCount + Number(program.sideOptional);
      const pins = 8 | 8<<5 | (i?10:9)<<10 | 1<<20 | 1<<26 | side<<29;
      const exec = program.wrapTarget<<7 | program.wrap<<12 |
                   (program.sideOptional ? 1<<30:0) | (i ? 7<<17 : 0);
      write(0x0f,mask<<8);
      for(let j=0;j<32;j++) write(0x10,program.words[j]??0);
      // Mirror the public sm_init sequence. Avoid relying on RAM at reset.
      write(0,0);
      write(reg,0x10000);
      write(reg+1,exec);
      write(reg+2,0x000c0000);
      write(reg+5,pins);
      write(reg+8,0);
      write(reg+2,0x800c0000);
      write(reg+2,0x000c0000);
      write(2,0x11111111<<i);
      write(0,mask<<4);
      write(0,mask<<8);
      write(reg+4,0);
      if(tx!==null) write(reg+6,tx);
      else writes.push(null);
    }
    install(0,prog,value);
    install(1,asm.assemble(helper),active==="mov-drive"?11:3);
    requireThat(writes.length===93,"Upload length");
    const mask=active==="off"?1:3;
    return {prog,writes,enable:mask|mask<<8};
  }
  function board(api,core,code,n) {
    const chip = api.load(core,new Uint8Array(0),n+280+11,true);
    for(const access of code.writes) {
      if(access) chip.tick(idle,0,2,access[0],access[1]);
      else chip.tick(idle,0,0);
      chip.tick(idle,0,0);
      chip.tick(idle,0,0);
    }
    chip.tick(idle,0,2,0,code.enable);
    const output=()=>chip.pins>>>8 & 7;
    requireThat(!output() && !(chip.pins>>>16),"Unexpected launch pins");
    const scan=[];
    return {
      output,
      edge(peer,poll) {
        const pc=chip.tick(idle|peer,0,poll?12:0,poll?0x23:0);
        requireThat(!(chip.pins>>>16),"Input direction changed");
        scan.push([output(),poll?pc:null]);
      },
      stop(peer) {
        chip.tick(idle|peer,0,2,0,0);
        const read = addr => chip.tick(idle|peer,0,12,addr);
        const level=read(3),count=(level>>>4)&15;
        requireThat(count<=4,"Unexpected RX depth");
        const status={level,debug:read(2),irq:read(4),pc:read(0x23),x:read(0x29),y:read(0x2a),
                      rx:Array.from({length:count},()=>read(0x27))};
        return {status,scan,tape:chip.capture()};
      }
    };
  }
  function run(api,fresh,asm,{a,b,left,right,mode,bit,n,helper}) {
    requireThat(["off","legacy","sticky"].includes(mode)||movMode(mode),"Unknown mode");
    requireThat(Number.isInteger(n) && n>=32 && n<=2048,"Choose 32–2,048 clocks");
    let plans=[],extra=force(helper,bit,mode);
    for(const [name,src,word,setting,aux] of [["A",a,left,mode,extra],["B",b,right,"off",helper]]) {
      try { plans.push(make(src,word,setting,aux,asm)); }
      catch(error) { throw Object.assign(new Error(name+" · "+error.message),{side:name,line:error.line}); }
    }
    function connect(poll) {
      const [first,second]=plans.map(code=>board(api,fresh(),code,n));
      for(let t=0;t<n;t++) {
        const l=first.output(),r=second.output();
        first.edge(r,poll);
        second.edge(l,poll);
      }
      const l=first.output(),r=second.output();
      return [first.stop(r),second.stop(l)];
    }
    const quiet=connect(false),trace=connect(true);
    for(const i of [0,1]) {
      requireThat(quiet[i].scan.every((row,j)=>row[0]===trace[i].scan[j][0]),"Observer changed outputs");
      requireThat(JSON.stringify(quiet[i].status)===JSON.stringify(trace[i].status),"Observer changed status");
    }
    return {n,plans,quiet,trace,helper:extra};
  }
  return {force,make,run};
})();
if(typeof module==="object") module.exports=twoEnds;
