# martec_mplcd second try

This non-blind retry leaves the score unchanged. The first valid row used to trigger a report and reset required 12 ms. SM2 now compares successive validated rows before unpacking. SM3 clears candidate and report flags at 10 ms. Checked unequal rows, a held command, identical consecutive bursts and both sides of the boundary.

## Declared send readings in order

```
[{"model":"Martec-MPLCD","id":2,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":15,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":14,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 250000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | build_fields (18) |
| 1 | append_sum (22) |
| 2 | emit_pwm (31) |

RX at 200000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | sample_pwm (24) |
| 1 | validate (29) |
| 2 | compare (8), unpack_fields (28) |
| 3 | burst_reset (4) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py martec_mplcd`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
4096 clocks including readout. No recordings or external decoder used.
