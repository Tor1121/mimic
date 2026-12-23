# Stop and step one machine

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Check the shared mode before interpreting INSTR or EXEC_STALLED. Measured mode shows the word at the PC and can report a blocked EXEC child.

Run this session from `sw/`. Machine 2 sends the low two bits of a word
to the pads and returns the remaining bits through RX. We stop just
before the push to see what will arrive.

```python
from mimic.debugger import Debugger
from mimic.host import Host, SMConfig
from mimic.spi import SpiBus
from mimic.sim import Sim

h = Sim().host
d = Debugger(h, 2)
d.halt()
# set pindirs, 3 / pull block / out pins, 2 / mov isr, osr / push block / wait 1 gpio 31
h.load_program([0xe083, 0x80a0, 0x6002, 0xa0c7, 0x8020, 0x209f], 2)
h.sm_init(2, SMConfig().set_set_pins(0, 2).set_out_pins(0, 2))
h.put(2, 23)
s = d.run_until(4)
print(s["pc"], s["asm"], s["padout"] & 3, s["isr"], s["rx"])
# 4 push block 3 5 0
s = d.step()
print(s["pc"], s["rx"], h.get(2))
# 5 1 5
d.resume()
```

Read `0x6002` from [the encoding table](isa.md#the-nine-instructions).
The top three bits `011` mean OUT, destination `000` means pins and
the low five bits `00010` mean two bits. With the default right shift,
23 is binary `10111`. The low `11` drives the pins (3), leaving `101`
(5) in the output register. MOV copies 5 to the input register.
At address 4 the push has yet to run, so RX holds zero words. After
stepping it holds one word, 5. [Debugger tests](../sw/tests/test_debugger.py)
check isolation, unsafe breakpoints, timeout cleanup and blocked steps.

For the SPI port, omit the simulation import and use `h = Host(SpiBus(xfer))`
with your [byte exchange function](registers.md#spi-framing), or use the
host already driving the chip. [The bus](../sw/mimic/spi.py) calls
`xfer(tx_bytes)` once per transaction. Lower chip select, exchange all
bytes in mode 0, most significant bit first, then raise chip select.
Return one received byte per sent byte, including the first status byte. The example
replaces machine 2's program and drives pads 0 and 1.

## What you can see

`halt()` clears just this machine's enable bit. It returns the same
dictionary as `snapshot()`, which only reads registers. Readings come
from successive bus transactions. Other machines, inputs, queue links,
store transfers and the divider can keep moving.

| Keys | Meaning |
| --- | --- |
| `sm`, `enabled`, `pc` | Machine number, enable bit and five-bit program address |
| `instr`, `asm` | Current word and disassembly with side-set and delay. A pending EXEC or forced word hides the memory word at the PC. |
| `x`, `y`, `isr`, `osr`, `isr_count`, `osr_count` | Scratch and shift registers and the two shift counts |
| `delay`, `exec_valid`, `phase`, `forced` | Remaining delay ticks, pending instruction, IRQ wait phase and host force |
| `tx`, `rx` | Queue levels in words. Inspecting them consumes nothing. |
| `pins`, `padout`, `padoe` | Shared 32-bit input vector including virtual pins, 16 output latches and eight output enables before output inversion |

The debugger cannot show queue contents, divider phase, watchdog
count, internal line coder state or instruction history. A stationary PC alone
cannot distinguish a loop from a stall. The pad latches cannot tell you
the voltage on a wire or which machine last wrote it.

## Where time changes

Start `step()` and `run_until(address)` halted. Both return a snapshot.
Use one host and a fixed program page. A page exchange can overwrite a
breakpoint. Both commands refuse an active swap, a pending force or a
half-finished IRQ wait.

* `step()` sets up the next PC including wrap, then forces the current
  word. A taken branch overrides that PC. A word supplied by MOV or OUT
  EXEC takes its own step. Forces bypass the divider and retry every chip
  clock. Each force discards leftover delay and resets the watchdog
  count. `resume()` lets remaining delay run normally. Host gaps stretch
  outputs and change when inputs, flags and queues are sampled. Timed
  protocols and line coding can give different data.
* `run_until(4)` temporarily writes `wait 1 gpio 31` at word 4. Pin 31
  always reads zero. The machine runs at its own rate until it reaches
  the word. The debugger disables it and restores the instruction before
  it executes. An equal starting PC returns immediately. Reading program
  memory requires forced jumps, so any initial delay is lost. The wait
  can still allow background autopull and reset the line coder. A watchdog
  could escape the wait and mandatory side-set could drive pins, so these
  configurations are refused. Step any pending EXEC first.
* Both take `timeout` in polls (default 1000) and raise `TimeoutError`.
  A missed breakpoint leaves the machine disabled and the word restored.
  A blocked step **remains live even while disabled**. The PC already
  shows fall-through. Satisfy the wait or supply the missing data, then
  check `d.snapshot()["forced"]` before stepping again.
