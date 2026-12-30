# wt1024 second try

This non-blind retry leaves the score unchanged. The old receiver sought a single short prefix and reported each row. SM0 now counts eight short marks and requires a long sync before each copy. SM2 checks both bytes and SM3 compares two verified bodies before extracting one reading. A mismatched pair and a damaged second copy both yielded no reading.

## Declared send readings in order

```
[{"model":"WT0124-Pool","id":170,"channel":3,"temperature_C":23.5,"mic":"CHECKSUM"}]
[{"model":"WT0124-Pool","id":170,"channel":2,"temperature_C":23.5,"mic":"CHECKSUM"}]
[{"model":"WT0124-Pool","id":170,"channel":1,"temperature_C":23.5,"mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 100000 Hz

| SM | Program (words) |
| --- | --- |
| 1 | pack_fields (14) |
| 2 | checks (29), tx_finish (5) |
| 3 | pulse_tx (28) |

RX at 100000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | leader (18), pulse_rx (19) |
| 1 | rows (32) |
| 2 | checks (29), rx_finish (8) |
| 3 | fields (11), publish (26) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py wt1024`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
4096 clocks including readout. No recordings or external decoder used.
