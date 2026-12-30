# Round five, second tries

These tries are **not blind**. We know the first results, and the facts below
come from the decoder and from measuring the recordings. They change no score:
[send 27 of 31, receive 16 of 31](../../../docs/held-out-5.md#results) stay.
(Later the independent review took `regency_fan` off both: 26 and 15.)

The chip and the library stay the frozen ones of round five. The writer gets
its first delivery back and the facts below, but not the recordings.

## For all

- Report exactly the listed keys. Do not add a field.
- Numbers are compared exactly.
- **A silence of 10 ms ends a burst** if it is also longer than ten times the longest
  pulse. Our first descriptions did not say so.

## Only the form was wrong

| Family | Correction |
| --- | --- |
| `bresser_3ch` | Leave out `button`: `model id channel battery_ok temperature_F humidity mic` |
| `funkbus_remote` | Leave out `type` and `subtype`: `model id battery_ok command group action repeat longpress mic` |
| `power_smart` | Leave out `data`: `model id channel button control mic` |
| `lacrossetx` | Rain keys are `rain_in` and `rain_raw` (the count). `rain_in` is 0.0105 times the count in IEEE single precision, then rounded to three decimals. 25 gives 0.262 |
| `wt450` | The sequence key is `seq`. Round `temperature_C` to three decimals. 20.9375 gives 20.938 |

## The signal was described wrongly or not completely

All times are measured medians in microseconds, high/low.

**`alectov1`** Leave out `button`. The row before the first 9030 separator is not empty: a recording can start
anywhere in a row, so it holds one bit or more, and it must be skipped. Then at least six
complete rows follow, often eight. Highs are 390 to 510, a zero has a low
of 1990 to 2090, a one 4010 to 4080. The burst ends with one more high of 230
to 400 and at least 10 ms of silence.

**`cotech_36_7959`** The message is 127 plain Manchester bits, a one is high then low, half 490. It starts with **nine
ones**, then `010100`, then the 112 payload bits. No leading zeros are
sent. The reserved payload bits (0 to 3, 40 to 43 and 57 to 59,
counted from zero) can hold any value, and the CRC covers them. The UV
key is `uvi`.

**`martec_mplcd`** A zero is 655/415, a one 300/760. Identical rows of 22 bits follow each
other with a low of about 9560 for as long as the button is held. A
burst ends with a silence of 10 ms or more, and one recording can hold several bursts. Report **one reading for each
burst** that has at least two identical rows, also if it equals the one before.

**`thermor`** A zero is 2100/788, a one 668/2214: the low depends on the bit. Sync pulses are 1420/1460, and a
recording can start in the middle of them, so accept fewer than 96. The last sync pulse has a
low of 5820. Each of the 13 rows ends with a longer low, 5107 after a zero and 6535 after
a one. After the last row comes a silence of 21 ms.

**`tr_502msv`** A zero is 1392/648, a one 730/1308. The first high of a packet can be 695. Three packets
of 21 bits follow each other with a low of 14.2 ms. That silence ends a burst, so report
**each packet**. The key is `socket_id`.

**`vion_c6500`** A zero is 278/268, a one 142/131. About five to eight pulses come first, the
first one can be cut. **Two sync pulses of 415/404 stand before each copy.** There are no
pauses of 800. The first copy has 82 bits, the second 81 or 82, then silence of
10 ms. The key of the instant speed is `wind_spd_km_h`.

**`wt1024`** A zero is 1838/1090, a one 665/792. The recording holds the same message twice. **Before each
copy come eight pulses of 370/600 and one of 9600/4970.** Then follow 49 bits, the last with a low of
27.5 ms. Report one reading for the pair.
