# tr_502msv second try

This non-blind retry leaves the score unchanged. An 84 ms timeout merged packets. SM1 now closes each packet at 10 ms. SM0 accepts the shorter first high down to 66 clocks. Publish socket_id and preserve the socket mapping. Checked a three-packet train with 14.2 ms gaps.

## Declared send readings in order

```
[{"model":"TR-502MSV","id":10,"socket_id":"2","command":"DIM","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":24,"socket_id":"2","command":"DIM","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":8,"socket_id":"2","command":"DIM","mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 50000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | build_frame (18) |
| 1 | drive_pwm (15) |

RX at 100000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | qualify (16) |
| 1 | collect (18) |
| 2 | unpack (27) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py tr_502msv`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
8500 clocks including readout. No recordings or external decoder used.
