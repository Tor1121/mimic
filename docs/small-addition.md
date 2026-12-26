# One small addition

Keep main unchanged while testing whether a program can remember a brief bus event without dedicating a machine to watching it.

| Addition | New capability and example | Existing users to protect | Added cell area (µm²) |
| --- | --- | --- | ---: |
| Capture entry into either masked pin pattern | Remember an SPI chip-select release even when it ends before the target's next check, without a polling loop. Use the existing IRQ flags 0 and 1. | SPI target, address decoders and programs sharing IRQs, including USB | pending |
| Four-input truth table in place of match B | Test either valid single-low Wiegand pulse in one registered condition, rejecting both-low and idle. Use pads 0–3 and existing input 30. | Second address decoder and programs reading pin 30 | pending |
| Byte strobes for addressed store writes | Update one byte of a packed I2C EEPROM image in one pushed command without reading its neighbour. Use the existing SRAM write mask. | Store RAM, byte lookups, word streams and page images | pending |

The [hardware limits](program-limits.md#chip-resources-and-the-host) include edge capture, truth tables and byte strobes. These three options keep the machine interfaces fixed. The [architecture](architecture.md) records how even a single additional FIFO link changed routing. [Status](../STATUS.md#known-gaps-and-risks) also records timing sensitivity and the SPI target's dependence on polling. A change has to earn its place at the current settings.

## Measurement plan

Compare each option alone against `0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e` with `make synth`. Drop anything over 10,000 µm² or requiring new signals to all machines. Then check the most useful survivor with a failing test on the control, RTL and model regressions, placement, global routing and estimated timing. No sign-off or board result is implied.

## Failing control test

The seven-instruction [SPI monitor](../sw/examples/spi_reframe.pio) waits for SCK. After three bits (`101`), CS goes high and low entirely within that wait. The next bytes are `39 C3` in hex. Both [the model test](../sw/tests/test_match_irq.py) (1, 2, 4 and 8 clocks high) and [the pin test](../test/match_pins.py) (2 clocks) returned `A7` first on the unchanged chip. That is the three stale bits followed by the first five new bits. The intended enable write went to an unused address. This tests the monitor, not a change to the shipped SPI target.
