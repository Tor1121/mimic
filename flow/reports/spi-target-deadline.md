# When the SPI target has the next bit ready

**Allow 14 chip clocks from the last rising edge of one byte to the
first rising edge of the next.** In mode 0, keep each high and each low
at least six clocks long. Allow at least eleven clocks from asserting
chip select to the first rise. The shipped program meets those MISO
deadlines even if the controller pauses for an arbitrary time during
any high or low. A uniform seven clocks per half-cycle gives about
3.43 MHz at 48 MHz. Inside a byte six per half-cycle gives 4 MHz.

These are digital limits. Count from the first sample of a changed
input, including that sample. Inspect the registered MISO data and
output enable **before** the chip updates on the sampling rise. No
allowance for pad delay or a controller's setup time is included.

## Where twelve clocks fail

Load `AA FF` as the two replies. Keep CS low for 18 clocks before
the first rise. Use six clocks high and six low, adding **15 clocks
low just before rise eight**. At rise nine the target is still driving
the last zero of AA. Its MOV at PC 6 writes the one on that very edge.
A controller sampling the old level reads zero. The same stimulus ran
on the Python model with the Verilog beside it for 248 clocks through
the ninth high. The two agreed, including on the wrong bit.

The pause tests in [test_spi_target.py](../../sw/tests/test_spi_target.py)
stop low before the first bit of each byte or high during the fifth.
They miss this combination. The watchdog can be checking CS when
the eighth rise arrives. After that rise the target has to collect the
last input bit, shift, count, **pull another byte and reset X**, wait for
the fall and drive MISO. The two extra instructions explain the gap.

| Controller or program | Extra low before rise eight | High + low after rise eight | MISO at rise nine | BTOR bound |
| --- | ---: | ---: | --- | ---: |
| Shipped, `spi_fast` | 15 | 6 + 6 | 0, one clock late | 135 |
| Shipped, `spi_short` | 14 | 6 + 7 | 0, one clock late | 135 |
| Shipped, `spi_cover` | 14 | 6 + 8 | 1, just in time | 136 |

## Scope and reproduction

Run `python3 verif/formal/programs/run.py spi` using the
[program proof tools](program-deadlines-2026-12-17.md#reproduce).
The [runner](../../verif/formal/programs/spi_reply.py) assembles
[spi_target.pio](../../sw/examples/spi_target.pio) and takes the registers
from the shipped driver. [The harness](../../verif/formal/programs/spi_reply.v)
runs the actual SM0 Verilog, one tick per clock with the default watchdog,
two synchronizer stages and registered writes to pad 3. SCK starts low,
CS starts high and falls once after startup. It stays selected. MOSI is
arbitrary. RX always has space. Each nonblocking PULL may see any byte
in the high eight bits, or an empty TX FIFO for which the reply is FF.

SBY and Yices passed the base case and induction step at depth 34.
The monitor counts rises independently of the program and checks
the pulls, bit order, output enable and data throughout the ready part
of every low. Assertions on X, Y, OSR, the PC and the watchdog at long
waits let induction cover an unlimited number of pauses and bytes.
No assumption makes the controller continue. Fixed waveforms are used
only in the covers and counterexamples, with BTOR depth 160.

The model tried both pause lengths to state repetition at bits two
and nine. It found **4–6 and 4–8 clocks** from fall to output change.
The other cover reaches six clocks at bit two after a 22-clock high
(bound 52). In an in-memory copy a NOP before `jmp rise` extends the
watchdog return from three to four instructions. The model finds
4–7 and 4–9. With the first rise at 27 and the second at 39, BTOR
catches the late second bit at bound 45. The runner requires each
expected failure at its specified bound.

The [full-core replay](usb-reply-deadline.md#full-core-replay) checks all three rows.

The proof does not cover deselection, a subsequent transaction, FIFO
implementation, RX data, sharing pads, the chip's own controller, or
electrical timing. The 14-clock rule is for the programmable SPI
target, separate from the dedicated host port.
