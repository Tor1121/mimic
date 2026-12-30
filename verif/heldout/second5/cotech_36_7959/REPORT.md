# cotech_36_7959 second try

This non-blind retry leaves the score unchanged. SM0 now waits for a falling midpoint after the first rise and supplies the 15-bit sync constant to SM1. The watchdog allows a full first high on reacquisition. Search for nine ones and 010100. Keep all reserved bits in the CRC, ignore them when extracting fields and label UV as uvi. Tested nonzero values in all three regions.

## Declared send readings in order

```
[{"model":"Cotech-367959","id":7,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uvi":4.3,"mic":"CRC"}]
[{"model":"Cotech-367959","id":6,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uvi":4.3,"mic":"CRC"}]
[{"model":"Cotech-367959","id":39,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uvi":4.3,"mic":"CRC"}]
```

## Instructions per machine

Counts are assembled words per program or page, with a limit of 32 each.
Omitted machines are idle. The sender is unchanged.

TX at 32000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | pack (32) |
| 1 | transmit (30) |

RX at 40000 Hz

| SM | Program (words) |
| --- | --- |
| 0 | manchester (20) |
| 1 | frame (32) |
| 2 | wind (30) |
| 3 | weather (29) |

## Local verification

From second5 run `PYTHONPATH=../../../sw python3 check.py cotech_36_7959`.
Synthetic direct-bus Sim checks passed at nominal timing and at 96% and
104%. The receiver recovered after a partial row, rejected damaged input
alone and decoded a good message following damage. The faulty PIO failed
the same good comparison. Each run took exactly the input length plus
2806 clocks including readout. No recordings or external decoder used.
