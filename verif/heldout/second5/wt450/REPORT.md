# wt450 second try

This non-blind retry leaves the score unchanged. Use seq for the counter and round temperature_C to three places (20.9375 gives 20.938).

## Declared send readings in order

```
[[{"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 1},
  {"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 2},
  {"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 3}],
 [{"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 1},
  {"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 2},
  {"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 3}],
 [{"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 1},
  {"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 2},
  {"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "seq": 3}]]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 62500 Hz

| SM | Program (words) |
| --- | --- |
| 0 | packet (22) |
| 1 | parity (20) |
| 2 | modulate (30) |

RX at 62500 Hz

| SM | Program (words) |
| --- | --- |
| 0 | widths (32) |
| 1 | decode (32) |
| 2 | bounds (30) |
| 3 | fields (26) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py wt450`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
3644 clocks including readout. No recordings or external decoder used.
