# PULL IfEmpty ignores its threshold when autopull is disabled

Draft for rp2040js 1.4.3 · 14 corpus cases · No matching open or closed issue found on 2026-12-13.

## Reproduce

```pio
.program pull_ifempty
pull ifempty block
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Set WRAP_TOP and WRAP_BOTTOM to 0. Disable autopull, threshold 32. Queue 13 then 27. Call `step()` twice. The output shift count starts at 32 after restart.

## Observed

The first step pulls 13 and clears the count. The second pulls 27, emptying TX.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §3.4.7.2. IfEmpty suppresses the pull until the output shift count reaches PULL_THRESH. With 0 bits shifted out of 32, the second iteration should preserve 13 and leave 27 queued. This condition applies independently of automatic pulling.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 551–559](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L551-L559). Line 553 gates the IfEmpty check on SHIFTCTRL_AUTOPULL. When that bit is clear the code takes a word regardless of the counter.
