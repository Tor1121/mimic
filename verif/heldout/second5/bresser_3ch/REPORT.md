# bresser_3ch second try

This non-blind retry leaves the score unchanged. The raw button flag was extra. Omit it in both directions and retain the bit on the wire.

## Declared send readings in order

```
[{"model":"Bresser-3CH","id":34,"channel":2,"battery_ok":1,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"Bresser-3CH","id":9,"channel":2,"battery_ok":1,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"Bresser-3CH","id":8,"channel":2,"battery_ok":1,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 32000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | compose (30) |
| 1 | waveform (28) |

RX at 80000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | widths (32) |
| 1 | hunt (13), payload (22), trailer_byte (19), boundary (24) |
| 2 | copies (31) |
| 3 | verify_sum (16), limits (32), edges (28), fields (18) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py bresser_3ch`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
5144 clocks including readout. No recordings or external decoder used.
