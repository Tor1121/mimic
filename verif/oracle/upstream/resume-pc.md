# OUT to PC advances one extra address after a TX stall

Draft for rp2040js 1.4.3 · 6 corpus cases · No matching open or closed issue found on 2026-12-13.

## Reproduce

```pio
.program resume_pc
out pc, 3
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Enable autopull, threshold 32, shift right. Leave wrap at 0–31. Start with TX empty. Call `step()` to stall, then `writeFIFO(5)`. Inspect PC before stepping again.

## Observed

PC is 6. With 5 preloaded before the step, PC is 5.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.2.4 and 3.4.5.2. OUT to PC is an unconditional jump. After TX supplies the low three bits 101, execution should resume at 5 regardless of the stall.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 904–918](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L904-L918). Line 907 loads the target through `outInstruction`. The PC destination clears `updatePC` at line 344, but line 917 calls `nextPC()` unconditionally.
