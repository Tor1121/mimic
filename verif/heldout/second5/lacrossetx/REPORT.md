# lacrossetx second try

This non-blind retry leaves the score unchanged. Use rain_raw for the count and rain_in for inches. Multiply with a single-precision factor and product before rounding to three places (25 tips gives 0.262). Expose the fixed allowance as DRAIN.

## Declared send readings in order

```
[{"model":"LaCrosse-TX","id":35,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":35,"temperature_C":24.2,"mic":"PARITY"}]
[{"model":"LaCrosse-TX","id":27,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":27,"temperature_C":24.2,"mic":"PARITY"}]
[{"model":"LaCrosse-TX","id":53,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":53,"temperature_C":24.2,"mic":"PARITY"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 20000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | compose (29) |
| 1 | sum_tx (17) |
| 2 | pwm (27) |

RX at 80000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | slice_pwm (31) |
| 1 | sum_rx (23) |
| 2 | verify_rx (17) |
| 3 | classify (24), decimal_value (25), publish (10) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py lacrossetx`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
3080 clocks including readout. No recordings or external decoder used.
