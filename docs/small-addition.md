# One small addition

Test match-triggered IRQs first because they let a single machine recover a byte boundary it missed while waiting for another signal.

| Addition | New capability and example | Existing users to protect | `make synth` total (µm²) | Change (µm²) | Decision |
| --- | --- | --- | ---: | ---: | --- |
| Main, four machines and two CRCs | Control | All | 3,014,214.98 | 0 | Keep as reference |
| Capture entry into either masked pattern | Remember an SPI chip-select release during a wait for SCK, with no polling machine. | SPI target, pad analyser, address decoders and users of IRQ 0/1 including USB, CAN and I2C | 2,969,831.62 | −44,383.36 | Test |
| [Four-input truth table](../flow/reports/small-addition/lut.patch) in place of match B | Test either valid single-low Wiegand pulse as one condition, excluding both-low and idle. | Second address decoder and other readers of input 30 | 2,971,597.67 | −42,617.31 | Set aside. Costs a comparator and still misses pulses between ticks. |
| [Byte strobes](../flow/reports/small-addition/bytes.patch) for addressed writes | Update one byte of a packed I2C EEPROM image in one pushed command without reading its neighbour. | Store RAM, byte lookups, word streams and page images | 3,041,016.09 | +26,801.11 | Drop at the 10,000 µm² limit |

## What synthesis measures

Each row starts from `0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. Apply either linked patch alone to that revision to repeat a rejected probe. All three passed `make lint`. None adds a machine port or a signal to all four machines. The first feeds the existing shared IRQ register, the second selects one of the low 16 bits of `PIN_MATCH_B` with pads 0–3 before its existing result register, and the third takes lane bit 27 from an addressed write at the store. The probes are mutually exclusive.

I ran `make synth` with Yosys 0.65+71 (`e56c6a954`) and the typical 1.20 V, 25 °C sg13cmos5l library. Two main runs gave the same total. **The apparent savings are misleading.** This target maps the simulation array into gates. The untouched store alone moved from 2,521,271.00 µm² to 2,476,546.19 with capture and 2,477,933.72 with the truth table. Subtracting that module gives **+341.45** and **+719.98** µm² respectively, both within the [architecture study's](architecture.md#lesson-3-finding-where-the-area-is-and-taking-some-back) synthesis noise. The byte probe changes the array itself, so that subtraction would remove the change being measured.

The [hardware limits](program-limits.md#chip-resources-and-the-host) explicitly include edge capture, truth tables and byte strobes. [Status](../STATUS.md#known-gaps-and-risks) records the SPI target's polling delay. A masked condition can represent a strobe at an address just as well as CS. Recording the event preserves both existing level comparisons and needs no new PIO instruction.

## Failing control test

The seven-instruction [SPI monitor](../sw/examples/spi_reframe.pio) waits for SCK. After three bits (`101`), CS goes high and low entirely within that wait. The next bytes are `39 C3` in hex. Both [the model test](../sw/tests/test_match_irq.py) (1, 2, 4 and 8 clocks high) and [the pin test](../test/match_pins.py) (2 clocks) returned `A7` first on the unchanged chip. That is the three stale bits followed by the first five new bits. The intended enable write went to an unused address. This tests the monitor, not a change to the shipped SPI target.

## The change under test

The [register](registers.md#remembering-a-match-experiment) at `0x6C` resets to zero. Bit 0 arms entry into match A on IRQ 0, bit 1 arms B on IRQ 1. Both use the existing IRQ set path. With both enables zero the new set term is always zero. No other register write or PIO instruction enables capture. Programs must reserve the chosen flags. Repeated events coalesce, and changing a mask while armed can itself cause an event.

With capture, both tests received `39 C3`. The single listening machine needs no watchdog or host service during the gap. This is a passive mode-0 monitor with dedicated SCK, eight core clocks per half-cycle and sufficient FIFO space. It does not drive MISO or change the existing target's timing contract. One clock high means one **sampled** clock in the digital test. A real asynchronous pulse can miss a sampling edge.
