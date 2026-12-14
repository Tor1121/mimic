# Resuming OUT after TX starvation overwrites side-set on an overlapping pin

Draft for rp2040js 1.4.3 · 6 corpus cases · No matching open or closed issue found on 2026-12-13. [#71](https://github.com/wokwi/rp2040js/issues/71) concerns the register used to decode optional side-set and direction.

## Reproduce

```pio
.program resume_sideset
.side_set 1
out pins, 1 side 1
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Enable autopull, threshold 32, shift right. Map OUT and mandatory side-set to GPIO 3, each with count 1, both writing levels. Start with TX empty and the output latch low. Call `step()`, then `writeFIFO(0)`. Inspect bit 3 of `pio.pinValues` without another step.

## Observed

Bit 3 goes high on the stall, then low when the word arrives. With zero preloaded it stays high.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.2.4, 3.5.1 and 3.5.6. Side-set takes effect immediately on a stall. The state machine continues the same instruction until it completes. Side-set takes priority over OUT on overlapping bits, so bit 3 should remain high.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 904–912](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L904-L912). Line 907 performs only the OUT write. The normal side-set application at lines 660–663 is bypassed when the wait clears.
