# PULL consumes a second TX word with autopull enabled and a full OSR

Draft for rp2040js 1.4.3 · 7 corpus cases · No matching open or closed issue found on 2026-12-13.

## Reproduce

```pio
.program pull_full
pull block
```

Use a fresh PIO0 SM0, program at address 0, PC 0 and reset register settings unless specified. Call `restart()` before stepping. Set WRAP_TOP and WRAP_BOTTOM to 0. Enable autopull with threshold 32. Queue 11 then 22 before execution. Call `step()` twice without shifting any bits.

## Observed

After the first step OSR is 11. After the second it is 22 and TX is empty.

## Expected

[RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) §§3.4.7.2 and 3.5.4.2. With autopull enabled, PULL is a barrier when the OSR is full. The shift count is zero after the first pull. The second should preserve 11 and leave 22 in TX.

## Suspected source

[`src/peripherals/pio.ts` at v1.4.3, lines 551–559](https://github.com/wokwi/rp2040js/blob/v1.4.3/src/peripherals/pio.ts#L551-L559). The early exit requires the IfEmpty flag at line 552. Plain PULL therefore reaches the FIFO read at line 559 even with a full OSR.
