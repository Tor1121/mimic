# Pulse link on E1

Use [the offline example](live) to send a message from one E1
simulation to another. The [sender](tx) and [receiver](rx) each
use three machines. Follow the received bytes from the pulse train
back to a FIFO read and try a one-bit program change. The two
independent checks on the [channel labels and closing flags](tx/README.md#one-boot-and-all-63-identifiers)
explain where a separate decoder disagrees. This follow-up does
not change the recorded outcome of the draw.

The [63-frame receiver capture](rx/evidence/series.json.gz)
preserves the SPI readbacks. All **504 channel values** agreed
with the requested inputs. In two frames the receiver had to
consume a final inserted zero before the closing flag. Both
frames passed. Recheck the channel values with
`python3 rx/channels.py rx/evidence/series.json.gz`.

## Replay the other three cases

For comparison, the frozen chip ran every unchanged program and
test from the three completed cases at revision
`d369219d12dfeaa5d33544c8aad8f9f680310ed1`.
The [reader](compare4b.py) opens the archived samples and the
[replay](replay4b.sh) in separate directories. Every entry,
including decoder errors, must match byte for byte. A repeat
with a mismatched Python installation failed this comparison
because the adapter added a warning to stderr. The table uses the
[repeat with matching libraries](compatibility/comparison.json).

| Replay | Tests | Clocks compared | Signal captures | Files matched |
| --- | ---: | ---: | ---: | ---: |
| [FSI](compatibility/fsi.tsv) | 20 | 42,196 | 15 | 45 |
| [MIPI RFFE](compatibility/mipi_rffe.tsv) | 9 | 123,696 | 6 | 24 |
| [IEC](compatibility/iec.tsv) | 12 | 2,606,592 | 12 | 36 |
| Total | 41 | 2,772,484 | 33 | 105 |

These are compatibility replays of published tests. They supply
no evidence about unseen programs. For a fresh run, prepare the
E1 checkout, replay simulator and native adapter as described
in [the transmitter instructions](tx). Use the interpreter that
matches the development headers used for the adapter. With those
paths set, run in this directory.

```sh
bash replay4b.sh "$work/e1" "$work/judge" "$work/compat"
cmp compatibility/comparison.json "$work/compat/comparison.json"
for name in fsi mipi_rffe iec
do
    cmp "compatibility/$name.tsv" "$work/compat/$name.tsv"
done
```
