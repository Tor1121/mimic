# power_smart second try

This non-blind retry leaves the score unchanged. The data byte belongs inside the ID. Omit the redundant data key in both directions.

## Declared send readings in order

```
[{"model":"PowerSmart-Remote","id":55,"channel":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
[{"model":"PowerSmart-Remote","id":4,"channel":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
[{"model":"PowerSmart-Remote","id":56,"channel":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 40000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | compose (26) |
| 1 | modulate (13) |

RX at 160000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | windows (32) |
| 1 | manchester (32) |
| 2 | verify (16) |
| 3 | fields (26) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py power_smart`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
256 clocks including readout. No recordings or external decoder used.
