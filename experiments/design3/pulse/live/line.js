// SPDX-License-Identifier: Apache-2.0
// Offline reader. No access to either instruction memory or model state.
"use strict";
const line = (() => {
  const period = 432000;
  function need(ok,reason) {
    if (!ok) throw new Error(reason);
  }
  const hex = a => Array.from(a,b=>b.toString(16).padStart(2,"0")).join("");
  const word = n => n.toString(16).toUpperCase().padStart(4,"0");
  function unhex(s) {
    need(typeof s==="string" && /^(?:[0-9a-f]{2})+$/.test(s),"Expected hexadecimal bytes");
    return Uint8Array.from(s.match(/../g),v=>parseInt(v,16));
  }
  function encode(id,channels) {
    need(Number.isInteger(id) && id>=1 && id<=63,"Choose a model ID from 1 to 63");
    need(Array.isArray(channels) && channels.length===8 &&
      channels.every(c=>Number.isInteger(c) && c>0 && c<2047),"Channels must be integers from 1 to 2046");
    const body = new Uint8Array(16);
    body[0] = id;
    for (let n=0; n<4; n++) {
      const x = channels[2*n] | (channels[2*n+1]<<12);
      body[3+3*n] = x;
      body[4+3*n] = x>>>8;
      body[5+3*n] = x>>>16;
    }
    return body;
  }
  function unpack(body) {
    need(body.length===16,"Expected a 16 byte message");
    const values = [];
    for (let n=3; n<15; n+=3) {
      const x = body[n] | (body[n+1]<<8) | (body[n+2]<<16);
      values.push(x & 4095,x>>>12);
    }
    return values;
  }
  function checksum(body) {
    let state = 0;
    for (const byte of body) {
      let rem = byte ^ (state>>>8);
      for (let i=0;i<8;i++) rem = (rem>>>1) ^ (rem&1 ? 0x8408 : 0);
      state = (state<<8 & 0xffff) ^ rem;
    }
    return state;
  }
  function strobe(body) {
    const data = new Uint8Array(2048);
    for (let i=0;i<32;i++) {
      const byte = body[i>>>1], nibble = i&1 ? byte&15 : byte>>>4;
      data.fill(nibble,i*64,i*64+64);
      data.fill(nibble+16,i*64+8,i*64+24);
    }
    return data;
  }
  function parse(wave) {
    need(wave.length===period && wave[0]===1 && wave[period-1]===1,"Missing idle or wrong clock count");
    const marks = [];
    let low = -1;
    for (let t=1;t<wave.length;t++) {
      if (wave[t]===wave[t-1]) continue;
      if (wave[t]===0) {
        need(low===-1 && (!marks.length || t===marks.at(-1).high+384),"High interval at clock "+t);
        low = t;
      } else {
        need(wave[t]===1 && low>=0 && (t-low===384 || t-low===768),"Low interval at clock "+low);
        marks.push({low,high:t,bit:(t-low===768 ? 1 : 0)});
        low = -1;
      }
    }
    need(marks.length>=160 && marks[0].low===2258 && marks.at(-1).high+384<=wave.length,
         "Partial or mistimed frame");
    const bytes = new Uint8Array(18);
    let runs = 0, index = 0;
    const inserted = [];
    for (let i=0;i<marks.length;i++) {
      const mark = marks[i], b = mark.bit;
      if (i<8 || i>=marks.length-8) {
        const k = i<8 ? i : i-marks.length+8;
        need(b===(k===0 || k===7 ? 0 : 1),"Incorrect flag");
        mark.kind = i<8 ? "Opening flag" : "Closing flag";
      } else if (runs===5) {
        need(!b,"Stuffed zero missing");
        runs = 0;
        inserted.push(i);
        mark.kind = "Stuffed zero";
      } else {
        mark.kind = index<8 ? "Model ID" : index<24 || (index>=120 && index<128)
          ? "Flags" : index<120 ? "Channel data" : "Frame check";
        mark.index = index;
        bytes[index>>>3] |= b<<(7-(index&7));
        runs = b ? runs+1 : 0;
        index++;
      }
    }
    need(index===144 && runs!==5,"Protected bit count or missing final zero");
    const body = bytes.slice(0,16), crc = (bytes[16]<<8)|bytes[17];
    return {marks,inserted,body:hex(body),id:body[0],channels:unpack(body),
            crc,expected:checksum(body),end:marks.at(-1).high+384};
  }
  return {period,need,hex,word,unhex,encode,unpack,checksum,strobe,parse};
})();
if (typeof module!=="undefined") module.exports = line;
