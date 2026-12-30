# funkbus_remote second try

This non-blind retry leaves the score unchanged. Type and subtype remain checked constants. Remove them from both declarations and results. Expose the polling allowance as DRAIN.

## Declared send readings in order

```
[{"model":"Funkbus-Remote","id":25,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","id":3,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","id":31,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 20000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | fields_tx (21) |
| 1 | fold (25), suffix (32), finish_tx (14) |
| 2 | modulate (32) |

RX at 80000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | intervals (31) |
| 1 | rows (32) |
| 2 | fold (25), suffix (32), finish_rx (19) |
| 3 | validate (29), publish (21) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py funkbus_remote`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
1024 clocks including readout. No recordings or external decoder used.
