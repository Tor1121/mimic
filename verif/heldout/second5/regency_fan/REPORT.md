# regency_fan second try

This try is not blind and changes no score. The decoder prints which command it
read and its value as two fields, `command` and `value`. The first program gave
one field, for example `fan_speed`. Only the names in the reading change. The
programs for the chip and the sender are the ones of the first try.

## Declared send readings in order

```
[{"model":"Regency-Remote","channel":11,"command":"fan_speed","value":"speed 5","mic":"CHECKSUM"}]
[{"model":"Regency-Remote","channel":7,"command":"fan_speed","value":"speed 5","mic":"CHECKSUM"}]
[{"model":"Regency-Remote","channel":8,"command":"fan_speed","value":"speed 5","mic":"CHECKSUM"}]
```

The instructions for each machine and the timing are in the
[first report](../../runs5/regency_fan/REPORT.md). `test_regency_fan.py` is the
first test with the new names.
