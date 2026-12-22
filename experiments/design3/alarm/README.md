# A warning on a live display

Change the four-bit input every clock. A second source can interrupt it
with either of two warnings. It must hold the warning until the request
falls, then reveal the **current** number on the same edge that clears
the indicator. The background never pauses. Two other machines reload
their instructions as fast as they can.

All four experiments use exactly the [same words](alarm.pio), clock,
register sequence and external inputs. The only two values that
change at setup are the policy bit and the output-controls bit.

| Fair service | PIO output controls | What comes out |
| --- | --- | --- |
| Off | Off | Workers 0 and 1 alternate. The warning never starts. |
| Off | On | Same. The first request from 3 never reaches the front. |
| On | Off | Both pages run. The background overwrites the warning. On each release a zero hides a valid number for one clock. |
| On | On | Both warnings hold. The first release shows 1 and the second shows 3, with no blank clock. |

## What to watch

Clocks start after setup. Intervals exclude the right endpoint. The
two synchronizer clocks are included. Times are digital simulation.

| Pin or event | First warning | Second warning |
| --- | ---: | ---: |
| Request on GPIO0 | [42,657) | [1287,1993) |
| GPIO5 when sampled | Low | High |
| SM3 page request | 46 | 1291 |
| SM3 released from page hold | 299 | 1487 |
| GPIO14 high | [300,660) | [1488,1996) |
| Four display bits | F for three clocks, then A | F for three clocks, then 5 |
| Live value restored | 1 at 660 | 3 at 1996 |

GPIO1–4 carry the input. Machine 2 mirrors it to GPIO8–11 on each
instruction. Machine 3 samples the selector after detecting GPIO0,
then uses SET on virtual pins 27–31 to load a page. The warning uses
OUT_STICKY, INLINE_OUT_EN and OUT_EN_SEL=4. The high bit of the
five-bit field makes the four displayed bits opaque. On the release
OUT the enable bit is clear. That removes the whole claim. Side-set
drops GPIO14 on this edge. The next SET fetches the arm page.
GPIO12 and 13 pulse when machines 0 and 1 run each newly loaded page.

Four 32-word pages consume 128 of 1,024 store words. The two workers
deliberately saturate the page engine. The [finite-wait proof](../fair)
covers this traffic. This example does not need another physical
change. Leave the input asserted until the page has run and wait for
the arm page to finish before making a second request. Events while
rearming can be missed. This is a demonstration of scheduling and
pin control, without safety certification.

## Reproduce

From the experiment checkout with the simulator tools installed, run

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
for v in c2 d2
do
  python3 -B "$lab/stage.py" --variant "$v" "$work/$v"
  make -C "$work/$v/verif/replay"
  mkdir "$work/$v-result"
  (
    cd "$work/$v/sw"
    PYTHONPATH="../verif/replay:.:$lab/alarm" REPLAY_LOG="$work/$v-result/alarm.tsv" \
      D3_ALARM="$work/$v-result" python3 -B -m pytest -q -p recorder "$lab/alarm/check_alarm.py"
  )
done
python3 -B "$lab/alarm/collect.py" "$work/c2-result" "$work/d2-result" "$work/captures.json"
cmp "$work/captures.json" "$lab/alarm/captures.json"
```

[Captured samples](captures.json) store three bytes per clock, zlib
compressed and base64 encoded. They give GPIO0–7 inputs, GPIO8–15
outputs after the edge, then PAGE_LOAD as read before that edge.
Each run compares a quiet host and a second instance reading status
on every clock. The samples for C2 and D2 were byte-identical. Each
variant passed 23,264 replay clocks including eight setups.
