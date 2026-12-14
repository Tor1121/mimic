# TLC5620 controller

**Verdict — Speaks it.** At a 40 MHz chip clock, one machine sent writes at
the specified maximum CLK of **1 MHz**. The pinned sigrok decoder recovered
three seeded sets of four DAC writes in each of four modes. The same
comparison rejected a deliberately broken program.

## What runs

The [TI data sheet, SLAS081E](https://www.ti.com/lit/ds/symlink/tlc5620.pdf)
gives the transfer in figures 1–4 and table 2 (pp. 3–4). With LOAD high,
the DAC takes A1, A0, RNG, then D7 through D0 on falling CLK edges.
Addresses 0 through 3 select A through D. RNG selects gain 1 or 2.
The 16-clock form prefixes five zeros in the don't-care positions.
The two bytes run consecutively with no extra pause.

By default pads 0–3 drive DATA, CLK, LOAD and LDAC respectively. The driver
sets the idle levels before enabling the outputs. In immediate mode LDAC
stays low and LOAD falling updates the addressed channel. In buffered mode
LDAC stays high during writes. Mark the last write of a group with
`commit=True` to pulse LDAC after LOAD rises and update all channels together.

- **8 of 32 instructions on one machine**, three OUT, two JMP, two SET
  and one blocking PULL. Both assemblers produced
  `98a0 6024 7f01 1b42 7241 1860 e200 e001`.
- The joined TX FIFO holds eight words. From the MSB down, one word holds
  the four-bit clock count minus one, the 11 or 16 serial bits, a local
  commit bit and unused low bits. Only the serial field reaches DATA.
  A stalled PULL keeps CLK low and LOAD high between complete commands.
- No store, lookup, addressed store write, PIN_MATCH or four-line host
  transfer. The SPI test used ordinary single-line host data. The four
  DAC signals carry one serial data bit and three controls.

## Timing on the model pads

Divider 5 gives a 125 ns tick. OUT raises CLK with DATA and JMP lowers
CLK, each for four ticks. The test checks every clock edge, the data
throughout both halves and both control signals, including the five
padding bits that do not appear in the decoded fields.

| Interval | TI p. 6 | Sim at 40 MHz |
| --- | ---: | ---: |
| CLK period within a word | ≥ 1 µs | 1 µs |
| DATA setup and hold at CLK falling | ≥ 50 ns each | ≥ 500 ns each |
| Last CLK falling to LOAD falling | ≥ 50 ns | 500 ns |
| LOAD low | ≥ 250 ns | 375 ns |
| LOAD rising to next CLK falling | ≥ 50 ns | ≥ 875 ns |
| LOAD rising to LDAC falling on commit | ≥ 0 ns | 125 ns |
| LDAC low pulse on commit | ≥ 250 ns | 375 ns |

With the FIFO fed, successive 11-bit writes start 470 chip clocks apart
(11.75 µs, about 85,106 writes/s). Padding adds 200 clocks and a commit
adds 20. The 5 MHz host SPI test includes a FIFO status read per write,
so it leaves gaps between commands while preserving 1 MHz within them.

## Evidence

From the repository root with pytest, sigrok-cli and an unmodified
libsigrokdecode checkout at `71f451443029322d57376214c330b518efd84f88`:

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
python3 -m pytest -q verif/heldout/runs3/tlc5620/test_tlc5620.py
```

Six tests passed. Four run the same three groups from seed 5620 through
`mimic.sim.Sim` with both word lengths and both update modes. One runs
codes 0, 255, 85 and 170 through `Sim(spi=True)`. Each sends the four
pad traces after setup to sigrok at 40 MS/s. The comparison covers
every field, LOAD and LDAC event, register write and voltage update in
order, including any errors. Each reference is set to 1.5 V. The expected
ideal voltage is 1.5 × code × gain / 256 (p. 3).

First immediate write, with the decoder prefix removed by the repository helper:

```text
DAC select: DACC
Gain: x2
DAC value: 234
Falling edge on LOAD
Setting DACC voltage to 2.74V
```

In buffered mode the last line instead read
`Setting DACC register value to 2.74V`. The three group updates were:

```text
Falling edge on LDAC
Updating voltages: DACA=0.95V DACB=2.14V DACC=2.74V DACD=2.44V
Falling edge on LDAC
Updating voltages: DACA=0.63V DACB=0.51V DACC=0.46V DACD=0.25V
Falling edge on LDAC
Updating voltages: DACA=2.02V DACB=0.80V DACC=0.30V DACD=2.58V
```

The sixth test reassembles the program with `out null, 1` in place of
`out pins, 1`. The clock and strobes still run. Sigrok decoded all 12
commands as DACA, gain x1, value 0. The test requires that specific wrong
result as well as a mismatch with the original requests.

## Scope

The interface is write-only. There is no digital reply to implement.
I did not emulate the DAC's analog outputs or measure settling. That would
require analog hardware. A board must also meet the 5 V part's input
thresholds (VIH at least 0.8 × VDD), with level translation if needed.
No extra chip feature was needed for the digital controller.

Elapsed time was about five minutes from checkout through verification,
plus about two minutes for the cloud environment to start.
