# Status

**The hardware is final, and its complete build passed at 48 MHz on December 29.** In simulation this chip speaks
[212 protocols and devices](docs/everything.md), all [40 invented ones](docs/invented.md) included. By our strict rule for
the processor beside the chip, 26 of the 40 count. No chip has been
made yet, and the FPGA board has not run this exact version.

Last updated: 2026-12-31. Every figure and every known gap is in [the detailed version](docs/status-in-detail.md).

## Where it stands

| | |
| --- | --- |
| Can it be made? | Yes, by every check we have: the complete build of this source passed (`gds` run 52417529541, commit `f891c23`), with Tiny Tapeout's precheck. [One check of the memory was replaced](docs/memory-waiver.md), and [three checks read a corrected outline of it](docs/two-step-check.md) |
| Speed | 48 MHz in the worst case, with 0.979 ns to spare for setup and 0.225 ns for hold. We chose 48 MHz because our full-speed USB uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. [Timing](docs/timing-margins.md) |
| Size | 8×4 tiles. Cells fill 55.41% of the core (54.64% of the die), and the memory another 11.60% of the core. [Area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| On the finished layout | All 68 pin tests pass. With the calculated wire delays 67 do. The other one looks 1 ns after a reset, and the chip needs up to 9.465 ns to let go of its pins. [The report](flow/reports/final-chip-52417529541.md) |
| Power | 6.54 mW with no program running and 7.91 mW in a full-speed USB transfer, by simulation |
| Existing Pico programs | 34 official examples and 22 by other people run unchanged |
| Blind tests | All 31 devices of the [last round](docs/held-out-5.md) work after a second try, 26 for sending and 15 for reading on the blind one. [Every round](docs/blind-trials.md) |
| Would the tests notice a fault? | We planted 2,327 small faults in the final chip. The checks catch 2,232, 80 are proven to change nothing and 15 do not build. [Every one](verif/mutation/final/README.md) |
| On an FPGA board | Earlier versions were a full-speed USB keyboard for a Windows laptop and answered 300 of 300 pings over a cable. [The bench record](flow/fpga/de10_standard/README.md) |

## What is next

The hardware is final since December 29, and no change to it is planned. Entries are due on
January 18.

1. **[Three tests on the FPGA board](docs/bench-48mhz.md) with the chip as we submit it:** 300 pings at 48 MHz, a USB
   keyboard, and both at once.
2. **[Five real parts](docs/parts-evening.md):** a temperature sensor, a display, a remote control, CAN and RS-485.
3. **[Eleven of the invented protocols](docs/invented.md) on real wires,** the ones in which the chip works alone.
4. **[Newcomers write a program](docs/your-turn.md).** People who have never seen Mimic try the three challenges.
5. **The write-up and a video,** then the entry.

## What is done

| When | What | Result |
| --- | --- | --- |
| December 30 | [40 invented protocols](docs/invented.md) | All 40 give right answers. The chip alone does 11. By a strict rule about the processor beside it 26 count, 10 do not and 4 can be read either way |
| December 30 | [Every planted fault](verif/mutation/final/README.md) on the final chip | None of 2,327 that matters goes unnoticed |
| December 29 to 30 | [Blind round 5](docs/held-out-5.md), 31 real devices | All 31 work after a second try. On the blind try 26 for sending and 15 for reading |
| December 29 | [The final build](docs/verification-log.md) | Every check passed at 48 MHz |
| December 10 to 22 | [Blind rounds 1](docs/held-out.md), [2](docs/held-out-2.md), [3](docs/held-out-3.md), [4](docs/held-out-4.md) and [4B](docs/held-out-4b.md) | 30 of 39, then 1 of 4 and 3 of 4 on the blind try. What failed led to new functions in the chip |

## What is not shown yet

- **No silicon.** Nobody has made the chip. The board has run earlier versions only.
- **Real signals.** The simulated wires have no slow edges and no reflections. USB and Ethernet have met one laptop and one
  short cable, and nobody has measured the USB signal.
- **Noise on the SPI wires.** The filter against it is proven and tested in simulation. The final version of it has only met quiet wires on the board.
- **The memory block itself.** The FPGA has its own memory, so the foundry's block has only been simulated and checked in
  the layout.

## What the chip does not do

- **Some programs have limits:** no CAN FD, only part of CAN's error handling, one USB endpoint at low speed. A new program
  can change most of these. [Which ones](docs/program-limits.md)
- **USB can miss a request** if the two wires change at just the wrong moment. A [variant with one more
  pin](verif/usb_registered/README.md) answered in all 96 tests aimed at this, but a few other requests still went
  unanswered. No board has run it.
- **USB at full speed takes all four machines.** [What fits together](docs/running-together.md)
- **It keeps a Pico's exact timing only with [one setting](docs/registers.md#pio_compat) on.**

[All of them, with numbers](docs/status-in-detail.md#known-gaps-and-risks).
