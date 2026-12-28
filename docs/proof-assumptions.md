# What do our proofs take for granted?

**No proof of ours rests on an unchecked sentence about the rest of the chip
any more, except where this page says so.** A proof looks at one block and
assumes something about its surroundings. On December 27 one such sentence
turned out false and had hidden two faults: a word could be lost when the
host read a queue while a link, a stream or a machine used it. So we went
through all of them. The search found no further fault in the chip. It found
three gaps in the evidence and one missing rule in the manual, all closed.

*An assumption* is something the solver may not violate. If the real chip can
violate it, the proof says nothing about that case.

## What was wrong

| Where | What it took for granted | What we found | Now |
| --- | --- | --- | --- |
| SPI port, `spi_props.vh` | Only the host changes a register | **False.** A queue changes by itself. Two faults were hidden behind it | Contents may change in any clock |
| SPI port, `spi_props.vh` | Word width and four-line mode stay the same during a transfer | Not guaranteed by anything. A host write changes them with chip select still low | They may change up to 8 clocks after the host's write. The proof passes. Without any rule it does not |
| SPI port, `spi_props.vh` | The spike filter's setting never changes | The host can switch it | [`filter_switch.v`](../verif/formal/filter_switch.v): switched in any clock, every edge of a clean wire is still seen exactly once. Spikes during the switch are not covered |
| The machine's older proofs (`sm`, `wdt`, `pin_plan`, `program/`, `programs/`) and `mrx` | The block is built with its default options | **The chip is built with other options.** So the proofs were about a slightly different circuit | [`same_build.py`](../verif/formal/same_build.py): with the options switched off, as after reset, the two builds agree in every register and output for ever. Eight wrong versions fail |
| Every program, `compare.sv` | A clock divider of 0 has no fraction | A rule of the RP2040 that our manual did not state and our library did not check. The random comparison left it out too | The manual states it, the library refuses it, and [`divider_zero.py`](../verif/lockstep/divider_zero.py) compares chip and model there |

## Guaranteed by another block

| Where | What it takes for granted | Who guarantees it |
| --- | --- | --- |
| Queue, `fifo.sby`; every program, `compare.sv` | The join bits change only after a flush, and no queue holds more than its depth | [`premises.py`](../verif/formal/premises.py), on the whole core |
| Every program, `compare.sv` | One write never forces an instruction and restarts a machine at once | `premises.py` |
| Store, `mimic_store.v` | The sequencer is busy for two clocks after a page word | `e1/progress.py`, case `structure`, on both blocks together |
| Store, `store.vh` | No access by the host in the first clocks after reset | `spi.sv` in the same folder |
| SPI faults, `window/spi.sv` | A register is never copied in the clock in which SCK falls | The SPI proof's own master, checked with one more assertion |
| SPI faults, `unnoticed/spi.sv` | The filter is on and the first register reads 0 just after reset | `unnoticed/startup.vh`, on the whole chip |
| Latches, `cfg_props.v` | Setup, then enable, with the data still | `seq.sby` |

## Guaranteed by the host

These are rules for whoever writes the host. The manual states each.

| What | Where it is stated |
| --- | --- |
| SPI mode 0, SCK no faster than an eighth of the clock for reads | [SPI framing](registers.md#spi-framing) |
| No restart, forced instruction or patched word while a program runs, for "every program" | [The scope of that proof](proved-for-every-program.md#what-the-first-theorem-says) |
| A quiet host, for the longest wait for a page. A busy host has no bound | [The same page](proved-for-every-program.md#why-a-page-request-can-wait-forever) |
| Chip select high for four clocks after reset | [Verification](verification.md), the SPI block |

## A chosen starting point

The reply proofs for USB and CAN do not run a whole packet. They start near
its end, in any state of a list. Nobody proves that a packet leads only to
those states, so real packets are sent to the model and the state is looked
at.

| Proof | Checked with |
| --- | --- |
| USB, `usb.v` | [`test_usb_start.py`](../verif/formal/programs/test_usb_start.py): 288 packets, three clock speeds, 16 phases, all on the list. The first run, with random phases, had 1,680 |
| CAN, `can_ack.v` | `test_can_ack.py`: four bit rates, every phase of an eighth of a bit |

This is a sample and not a proof.

## No assumption at all

`one_taker.py`, `same_build.py`, `e1/schedule.py` and the comparison of the
layout with the Verilog start from any state. Every proof starts with a reset
or from any state, so a second reset at any time is covered. The two halves
of the Manchester receiver's clock alternate, which every clock does.

## What the random tests never vary

- [The random comparison](../verif/lockstep/stimulus.py) works at the register
  bus, where a read takes one clock. Through SPI it is a copy first and a
  removal later. That is how the two faults were missed. `test/host_reads.py`
  now covers it through the pins.
- It keeps `h_hold` and `h_got`, the two signals of the repair, at "no read
  under way". `one_taker.py` leaves them free.
- It never writes a divider of 0 with a fraction (see above).

## Repeat it

```sh
make formal
make -C verif/lockstep MODULE=divider_zero COCOTB_TEST_MODULES=divider_zero
cd verif/formal/programs && PYTHONPATH=../../../sw python3 -m pytest -q test_usb_start.py
```

The per-program proofs (`verif/formal/programs/run.py`) and `pin_plan.sby` are
in no automatic check. Both were run again by hand on this chip and pass.
