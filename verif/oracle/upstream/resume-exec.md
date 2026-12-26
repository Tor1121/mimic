# A stalled OUT to EXEC fetches the next instruction before running the injected one

Draft for rp2040js 1.4.3 · 3 corpus cases · No matching open or closed issue found on 2026-12-13.

## Reproduce

```pio
.program resume_exec
out exec, 16
set y, 9
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Enable autopull, threshold 32, shift right. Leave wrap at 0–31 and Y at 0. With empty TX, call `step()`, then `writeFIFO(5)` (the 16-bit encoding of a jump to 5). Call `step()` once more.

## Observed

After the write, PC is 1 and EXEC is pending. The next step sets Y to 9 before dispatching the jump. PC ends at 5, so checking only the final PC misses the stray write.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.4.5.2 and 3.5.7. The instruction shifted out must execute on the very next cycle in place of a fetch. The jump takes control at address 5 with Y still zero.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 904–918](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L904-L918). Line 907 sets the EXEC latch via lines 355–356. The resume path bypasses the dispatch at lines 665–667. The next ordinary instruction reaches that dispatch only after its own side effects.
