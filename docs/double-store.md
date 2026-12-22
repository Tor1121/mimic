# Can C2 keep a complete two-way exchange?

## December 22, 2026 · UTC

**The extra capacity earns a layout trial. Submission remains open.**
A service technician reading a device after an exchange needs both frames
even if the sender has disconnected. The host can set up the job and
leave. The later reader has no copy of the request or reply, no saved
wire trace and no way to ask either peer to repeat a frame.

### 16:07–16:09 · Before layout

* The first fetch was blocked. The retry filled only FETCH_HEAD. I used
  its two objects for the local tracking ref at `08a804d` and the local
  candidate tag at `03cca9e`. The [handover](../experiments/design2/HANDOVER.md),
  [earlier trial](codex-experiment-2.md#two-frame-buffers),
  [C2 notebook](codex-experiment-3.md) and [store study](store-study.md)
  are in the base. I used `21c88f7:docs/memory-waiver.md` from origin/main
  because the file is absent on this branch.
* The original store patch did not apply directly. A three-way application
  left three conflicts. I combined the two register tables and retained
  C2's page policy and bus slot while decoding STORE_BANK at 0x66. Bits
  0 through 3 select host, send, receive/lookup and pages. Reset selects
  the low half for all four. The port remains shared. The new
  [patch](../experiments/double_store/banks.patch) includes the earlier
  bank tests. No existing test changed. A fresh staging reproduced the
  complete tree `e8fb40589b9d9ffc04552739a46baf6fb07f75fb` and the RTL
  tree is `3a6105aa4ca2ef223de93bb525fdba78f3944a97`.
* The first recorder launch preceded the end of compilation and found no
  executable. After both builds the [capture](../experiments/double_store/check_capture.py)
  ran on the model and each recording matched RTL. Same 48 MHz paired
  program, 1,514 bytes each way before FCS, independent payloads, one
  release, then 62,000 clocks without host access. Both sent the exact
  outgoing bytes and delivered the incoming bytes with a good CRC.

| Circuit | Replay clocks | Changed words in the outgoing record after reception |
| --- | ---: | ---: |
| [C2](../experiments/double_store/results/c2.tsv) | 67,035 | 500 of 763 |
| [C2 with RX in bank 1](../experiments/double_store/results/wide.tsv) | 67,044 | 0 of 763 |

The [overlap program](../experiments/design2/paired) already solves
simultaneous transmission and reception. **Retention** changes the
answer. The two independent 1,500-byte payloads alone require 24,000 bits
in the worst case. Even granting software every one of the 5,724 external
state bits counted on the C2 request-40 netlist and all 16,384 SRAM bits
gives only 22,108 bits. Allow even an extra 16 bits for the SRAM output
and the deficit is still 1,876 bits. At a fixed readout time two different
exchanges must yield the same state. Compression cannot guarantee recovery.
The seeds reproduce this example only. The job accepts arbitrary payloads.

### 16:09 onward · First physical trial

The first configuration attempt could not write its default cache.
Using the installed cache succeeded. At 16:10 I started a full offline
build from the staged archive in `/workspace/ds-first`, run `wokwi`,
container `double-store-first`. Support revision `a329b99`, kit
`e73adb4`, image `262e41929dc9`, 20.833333 ns, 40% requested.
The previous 16 diodes belong to a different circuit. This trial must
finish its own antenna repair and extraction.

Require final setup and hold, clean routing and antenna reports, both
rails connected and measured, final grid and real stripe geometry,
zero overlaps and matching LVS. Require completed whole-chip DRC,
every reported box inside this instance using the wide map and final
DEF, no Metal4 rule, and full precheck including the foundry deck
without suppression polygons. Only after clean results try three
distinct actual densities with the extra hold pass. Each needs at
least +0.50 ns setup and +0.15 ns hold, targeting +0.30 ns hold.
Changed-line faults and all-software comparison against C2 follow that gate.

### Repeat the simulation

Run from this checkout with the simulation tools on PATH.

```sh
set -e
d=experiments/double_store
work=$(mktemp -d)
python3 -B experiments/design3/stage.py --variant c2 "$work/c2"
bash "$d/stage.sh" "$work/wide"
make -C "$work/c2/verif/replay"
make -C "$work/wide/verif/replay"
REPLAY_LOG="$work/c2.tsv" bash "$d/capture.sh" "$work/c2" 0
REPLAY_LOG="$work/wide.tsv" bash "$d/capture.sh" "$work/wide" 1
```
