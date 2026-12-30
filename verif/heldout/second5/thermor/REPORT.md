# thermor second try

This non-blind retry leaves the score unchanged. SM1 previously aborted on the long low after the final sync. It now ignores a separator with zero buffered bits and aborts on overrun. SM0 already separates both data lows from both row gaps and SM2 accepts a shortened sync train. Tested a cut first sync, 19 complete sync pulses and all 13 rows.

## Declared send readings in order

```
[{"model":"Thermor-DG950","id":20,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":50,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":59,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 500000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | tx_fields (29), tx_temperature (25), tx_wind (25), tx_tail (26) |
| 1 | tx_pwm (32) |
| 2 | tx_finish (7) |

RX at 50000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | rx_marks (32) |
| 1 | rx_rows (32) |
| 2 | rx_block (29) |
| 3 | rx_collect (12), rx_pair_a (32), rx_pair_b (27), rx_temp (27), rx_rain (16), rx_direction (30), rx_count (22), rx_checksum (18), rx_optional (14), rx_header (32), rx_values (27), rx_weather (19), rx_wind (19), rx_commit (5) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py thermor`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
10000 clocks including readout. No recordings or external decoder used.
