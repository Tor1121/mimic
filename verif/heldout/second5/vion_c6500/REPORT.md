# vion_c6500 second try

This non-blind retry leaves the score unchanged. Replace the assumed 800 us separators with two long sync pulses before each copy. SM0 discards the initial fragment. SM2 retains the 77-bit comparison and checksum. SM3 times 10 ms from the fall independently of mark classification. Use wind_spd_km_h and include store readout in DRAIN. Tested both second-copy lengths and consecutive bursts.

## Declared send readings in order

```
[{"model":"Vion-C6500","id":42,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_spd_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":10,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_spd_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":4,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_spd_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 500000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | fields (28) |
| 1 | pack (14) |
| 2 | repeat_rows (28), second_row (14) |
| 3 | pwm (27) |

RX at 500000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | classify (29) |
| 1 | collect (31) |
| 2 | capture (32), compare_rows (32), discard_row (6), verify_sum (24), average (25), maximum (25), instant (25), identifier (15), save (29), quiet (7) |
| 3 | silence (3) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py vion_c6500`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
6118 clocks including readout. No recordings or external decoder used.
