// SPDX-License-Identifier: Apache-2.0
// Drive only port levels between enable and the final CTRL write.
const taughtPins = (() => {
  "use strict";
  function requireThat(value, message) {
    if (!value) throw new Error(message);
  }
  function lessons(mapping, requests, phase) {
    requireThat(/^[0-9a-f]{15}$/i.test(mapping), "Provide 15 hex replies, one each for keys 1 through F.");
    requireThat(/^[1-9a-f]{1,1024}$/i.test(requests), "Use 1–1,024 keys. Each must be 1 through F.");
    requireThat(Number.isInteger(phase) && phase >= 0 && phase < 198, "Choose a phase from 0 through 197.");
    const table = [...("0"+mapping)].map(d=>parseInt(d,16));
    const keys = [...requests].map(d=>parseInt(d,16));
    const levels = Array(70+phase).fill(0);
    for (let i=1; i<=15; i++) {
      const observation = i | (table[i]<<4);
      levels.push(...Array(16).fill(observation|0x8000),...Array(8).fill(observation));
    }
    const commit = levels.length;
    levels.push(...Array(10).fill(0xc002),...Array(400).fill(2));
    const first = levels.length;
    levels.push(...keys.map(key=>key<<1),...Array(6).fill(2));
    return {levels,keys,table,first,commit,phase};
  }
  function capture(chip, lesson, fair) {
    const {levels,keys,table,first,commit} = lesson;
    const request = commit+5;
    const pins = new Uint8Array(levels.length), ready = [];
    let previous = 0;
    for (const [i,port] of levels.entries()) {
      chip.tick(256|port,0,0);
      requireThat(!(chip.pins & ~0xf700), "Unexpected pin or enable");
      const out = chip.pins>>>8;
      pins[i] = out;
      if ((out & 3) !== previous) {
        previous = out & 3;
        ready.push(i);
      }
    }
    // The input remains key 1 after the query stream.
    const tick=(flags=0,addr=0,value=0)=>chip.tick(258,0,flags,addr,value);
    tick(2,0,0);
    for(let i=0;i<410;i++)tick();
    tick(2,27,0); tick();
    const code=[];
    for(let i=0;i<32;i++) {
      code.push(tick(12,28));
      tick();
    }
    requireThat(code[0]===0xa00b && code[1]===0xb803,"Control words changed");
    for(let key=1;key<=15;key++) {
      requireThat(code[2*key]===(0xe000 | table[key]) && code[2*key+1]===0xa0a0,
                  "Wrong SRAM data for key "+key);
    }
    const replies = [];
    if(fair) {
      const grant=200+198*Math.ceil((request-200)/198);
      requireThat(ready.length===2 && ready[0]===grant+100 && ready[1]===grant+199 &&
                  (pins[ready[0]]&3)===1 && (pins[ready[1]]&3)===3,"Ready signals out of phase");
      for(const reg of [0x44,0x54])for(let i=0;i<32;i++){
        tick(2,reg,i);
        tick(12,reg-1);
        requireThat(tick(12,reg)===code[i],"Fetched instruction differs from SRAM");
      }
      for (const [i,key] of keys.entries()) {
        const value = pins[first+i+3]>>4;
        requireThat(value === table[key],"Incorrect reply at clock "+(first+i+3));
        replies.push(value);
      }
    } else {
      requireThat(!ready.length && !pins.some(v=>v & 0xf3),"Unexpected fixed-order reply");
    }
    for(let i=0; i<pins.length; i++) {
      const active = i===0 || (i>=102 && (i-102)%99===0 && !ready.includes(i));
      requireThat(Boolean(pins[i]&4)===active,"Background changed at "+i);
    }
    return {pins,ready,code,replies,tape:chip.capture(),request};
  }
  function prepare(api, fresh, upload) {
    requireThat(upload.length===485*16 && upload[4]===2 && upload[5]===0x6b && upload[6]===1,
                "Missing page order control");
    const a = api.load(fresh(),upload,3400,true);
    const b = api.load(fresh(),upload.slice(16),3400,true);
    let available = true;
    return lesson => {
      requireThat(available,"Prepare both chips again");
      available = false;
      const fair=capture(a,lesson,true), fixed=capture(b,lesson,false);
      requireThat(fair.code.every((w,i)=>w===fixed.code[i]),"Different training programs");
      return {lesson,fair,fixed};
    };
  }
  return {lessons,prepare};
})();
if(typeof module==="object")module.exports=taughtPins;
