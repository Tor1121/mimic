// Runs PIO programs on rp2040js (the PIO emulator used by Wokwi) and prints,
// for every case, the architectural state after each completed instruction.
//
//   node run_pio.js cases.json > traces.json
//
// rp2040js is used as an independent second opinion on instruction semantics.
// It was written by other people from the same datasheet, so where it and the
// Mimic model agree, a misreading would have to be shared by both.
//
// The environment around the state machine follows a fixed policy that
// differential.py mirrors exactly on the Mimic side:
//   * RX FIFO is emptied after every step (so it is never full)
//   * a machine starved of TX data gets the next word of the case's stream
//   * a machine stalled on WAIT gets what it is waiting for, once
//   * pads change after given instruction counts
//   * pins 16..23 mirror the IRQ flags, which is Mimic's pin map
// Two deliberate corrections are applied to the emulator, and counted:
//   out32   a 32-bit OUT leaves the OSR unchanged in rp2040js, where a real
//           shifter leaves zero
//   exec16  rp2040js decodes all 32 bits of a value given to EXEC, so one with
//           high bits set matches no opcode and nothing runs; an instruction
//           is 16 bits
'use strict';
const fs = require('fs');
const { RP2040 } = require('rp2040js');

const WAIT_PIN = 1, WAIT_TXFIFO = 3, WAIT_IRQ = 4, WAIT_OUT = 5;

const mcu = new RP2040();
const pio = mcu.pio[0];
for (const g of mcu.gpio) g.padValue = 0x56;          // input enable, as after reset on silicon

let exec16 = 0;
for (const m of pio.machines) {
  const execute = m.executeInstruction;
  m.executeInstruction = function (opcode) {
    if (opcode >>> 16) exec16++;
    return execute.call(this, opcode & 0xffff);
  };
}

let pinState = new Array(30).fill(false);
function setPin(i, v) {
  if (pinState[i] !== v) { pinState[i] = v; mcu.gpio[i].setInputValue(v); }
}
function applyPads(pads) { for (let i = 0; i < 16; i++) setPin(i, !!((pads >> i) & 1)); }
function mirrorIrq() { for (let i = 0; i < 8; i++) setPin(16 + i, !!((pio.irq >> i) & 1)); }

function runCase(c) {
  for (const m of pio.machines) {
    m.x = m.y = m.pc = 0;
    m.inputShiftReg = m.outputShiftReg = 0;
    m.execValid = false; m.waiting = false; m.waitType = 0; m.updatePC = true;
    m.rxFIFO.reset(); m.txFIFO.reset();
    m.restart();
  }
  pio.irq = 0; pio.pinValues = 0; pio.pinDirections = 0;
  pio.fdebug = 0; pio.txStall = 0; pio.rxStall = 0;
  pio.instructions.set(c.prog);

  const m = pio.machines[c.sm];
  m.execCtrl = c.execctrl >>> 0;
  m.shiftCtrl = c.shiftctrl >>> 0;
  m.pinCtrl = c.pinctrl >>> 0;
  m.pc = c.start || 0;

  let pads = c.pads0, si = 0, pushed = 0, acted = false, out32 = 0;
  exec16 = 0;
  const sched = new Map(c.pad_sched);
  applyPads(pads);
  for (; si < c.preload; si++) { m.writeFIFO(c.stream[si] >>> 0); pushed++; }

  const trace = [];
  let rx = [];
  let end = 'limit';

  const drain = () => { while (!m.rxFIFO.empty) rx.push(m.readFIFO() >>> 0); };
  const snap = () => {
    if (m.outputShiftCount >= 32 && m.outputShiftReg !== 0) { m.outputShiftReg = 0; out32++; }
    trace.push([m.pc, m.x >>> 0, m.y >>> 0, m.inputShiftReg >>> 0, m.inputShiftCount,
      m.outputShiftReg >>> 0, m.outputShiftCount, pushed, m.txFIFO.itemCount,
      m.txFIFO.peek() >>> 0, pio.irq & 0xff, pio.pinValues & 0xffff, pio.pinDirections & 0xff, rx]);
    rx = [];
    acted = false;
    const p = sched.get(trace.length - 1);
    if (p !== undefined) { pads = p; applyPads(pads); }
  };

  try {
    loop:
    while (trace.length < c.max_instr) {
      mirrorIrq();
      if (m.waiting) {
        m.checkWait();
        drain();
        if (!m.waiting) { snap(); continue; }
        if (acted) { end = 'deadlock'; break; }
        acted = true;
        switch (m.waitType) {
          case WAIT_PIN: {
            const n = m.waitIndex, pol = m.waitPolarity;
            if (n < 16) {
              pads = pol ? (pads | (1 << n)) : (pads & ~(1 << n));
              applyPads(pads);
            } else if (n < 24) {
              pio.irq = pol ? (pio.irq | (1 << (n - 16))) : (pio.irq & ~(1 << (n - 16)));
            } else { end = 'deadlock'; break loop; }
            break;
          }
          case WAIT_IRQ:
            pio.irq = m.waitPolarity ? (pio.irq | (1 << m.waitIndex)) : (pio.irq & ~(1 << m.waitIndex));
            break;
          case WAIT_TXFIFO:
          case WAIT_OUT:
            if (si >= c.stream.length) { end = 'starved'; break loop; }
            acted = false;
            m.writeFIFO(c.stream[si++] >>> 0); pushed++;
            drain();
            if (!m.waiting) snap();
            break;
          default:
            end = 'deadlock'; break loop;
        }
        continue;
      }
      m.step();
      drain();
      if (!m.waiting) snap();
    }
  } catch (e) {
    if (!(e instanceof RangeError)) throw e;
    end = 'exec-loop';                                // unbounded EXEC recursion
    m.execValid = false;
  }
  return { id: c.id, end, trace, out32, exec16 };
}

const cases = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = cases.map(runCase);
process.stdout.write(JSON.stringify(out));
