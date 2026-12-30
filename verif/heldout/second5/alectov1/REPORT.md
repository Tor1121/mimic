# alectov1 second try

This non-blind retry leaves the score unchanged. SM2 used to require an empty first row. It now discards any first row up to the separator and keeps the row and checksum tests on the following six. Button stays on the wire only. Also checked eight rain rows after a single leading bit.

## Declared send readings in order

```
[
  {"model":"AlectoV1-Temperature","id":16,"channel":2,"battery_ok":1,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"},
  {"model":"AlectoV1-Temperature","id":39,"channel":1,"battery_ok":1,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"},
  {"model":"AlectoV1-Temperature","id":63,"channel":3,"battery_ok":1,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"}
]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 8000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | pack (21) |
| 1 | replay (10) |
| 2 | pulse (31) |

RX at 32000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | gaps (30) |
| 1 | collect (21), verify (26), trailer (32) |
| 2 | startburst (16), secondthird (27), fourthfifth (30), subsequent (15), discard (10) |
| 3 | choose (28), pairrows (21), dispatch (19), decimal (27), temperature (27), rainfall (9), wind (25), common (21), remainder (5) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py alectov1`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
4096 clocks including readout. No recordings or external decoder used.
