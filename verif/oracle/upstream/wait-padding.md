# WAIT for low on input 30 or 31 stalls indefinitely

Draft for rp2040js 1.4.3 · 17 corpus cases · No matching open or closed issue found on 2026-12-13. [#85](https://github.com/wokwi/rp2040js/issues/85) concerns MOV input masking.

## Reproduce

```pio
.program wait_padding
wait 0 gpio 30
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Leave IN_BASE at 0. Call `step()` twice. Repeat with index 31. The relative form also reproduces with `wait 0 pin 2` and IN_BASE 28.

## Observed

The machine remains waiting at PC 0, even after another wait check.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.1, 3.4.3.2 and 3.5.6.2. The 30 GPIO inputs are padded with zeroes to 32 bits. Absolute selection skips rotation. Relative selection adds IN_BASE modulo 32. Both select a zero here, so the low wait should finish on the first step and advance to PC 1. A high wait should remain blocked.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 874–880](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L874-L880). The bounds check at line 876 requires a GPIO object for either polarity. It never compares the padded zero with the requested level.
