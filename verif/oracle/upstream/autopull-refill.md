# Autopull waits until the next OUT, so JMP sees an empty OSR despite queued data

Draft for rp2040js 1.4.3 · 7 corpus cases · No matching open or closed issue found on 2026-12-13.

## Reproduce

```pio
.program autopull_refill
out null, 1
jmp !osre 4
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Enable autopull with threshold 1, shift right. Leave wrap at 0–31. Preload 3 then 7. Call `step()` twice. Inspect the shift count and TX level after the first step, then PC after the second.

## Observed

The OUT leaves count 1 and one word in TX. JMP falls through to PC 2. A separate one-instruction check also fails. Restart a fresh machine with the same settings, preload 7 and execute just `nop`. The word stays queued.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.4.2.2 and 3.5.4.2. The OUT reaches threshold with data available, so it should refill from 7 and reset the count to zero. JMP should take target 4. On a non-OUT cycle an empty OSR also refills from queued TX, so the NOP check should consume 7. These checks avoid reading an undefined OSR value with MOV.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 522–538](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L522-L538). The automatic pull check occurs before OUT. There is no corresponding refill after the count changes at lines 438–441 or on ordinary non-OUT cycles. The branch at line 263 then sees the stale count.
