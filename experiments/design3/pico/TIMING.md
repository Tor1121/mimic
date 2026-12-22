# Does a restart or an injected NOP cost an instruction?

The two original RP2040 probes in commit
`21c88f7e7f1ed4f8cab09aa5172944507686d4cf` ask different questions.
The [December 22 extra capture](measured/2026-12-22/pico-2026-12-22-extra.txt)
includes both sets of readings. The separate December 22
[TXSTALL measurement](README.md#does-a-nonblocking-pull-set-txstall)
answered a separate question about an empty nonblocking PULL.

| Pinned file | Observation |
| --- | --- |
| `verif/silicon/pio_restart_edge.py` | Two machines execute nonblocking PULL on every clock. Does restarting one leave their stopped program counters one word apart? |
| `verif/silicon/pio_inject_delay.py` | Stop after a NOP with a 31-tick delay. Does forcing a plain NOP let the next instruction execute on the first tick after re-enabling? |

## Run both on one board

Use a spare RP2040 with MicroPython, no external connection except the USB
cable and no startup task using PIO0. The original programs configure
SM0 and SM1, replace PIO instructions and change register, queue and debug
state. They have no pin writes. The command uses a soft reset between
programs. No files are installed on the board. Power-cycle it before
other work. The saved transcript and sources go to a **new** host folder.

Run from a clone with the pinned commit available. Install `mpremote` on
the host and substitute the selected serial port.

```sh
d=experiments/design3/pico
python3 -B "$d/timing_pair.py" --port /dev/ttyACM0 timing-01
python3 -B "$d/timing_pair.py" --check timing-01
```

The [launcher](timing_pair.py) reads both original scripts using `git show`,
verifies their SHA-256 digests and runs them unchanged. It never switches
branches. If the commit is absent locally, append `--sources /path/to/files`
to the first command with both original scripts in that folder.
The same digests apply. The second command works offline. It checks the
saved sources, identity query, status, file digests, chip part number,
row order, both zero and both one controls and all observation values.
It does not contact a device. The digests can detect accidental changes.
They do not authenticate the origin of a capture.

Exit 0 means the readings match D2 with bit 5 set. Exit 1 reports at least
one different observation. Exit 2 means no conclusion, including a failed
calibration, partial transfer or an existing output folder. Keep `raw.txt`,
`stderr.txt` and all other files for any outcome.

## Read the seven values

The two **hand predictions** were `0 1 0 0 0 1 0` for direct issue and
`0 1 0 0 0 1 1` for the original queue with bit 2 either off or on.
The recorded vector is **`0 1 1 1 0 1 0`**. All four controls passed.
The original reader would return 1 on these values. A separate IRQ
counter found one extra clock for instruction issue in all 16 rounds.
Retaining a delay is compatible with that extra clock.

| Row | Direct | Queued | Pico W | Meaning |
| --- | ---: | ---: | ---: | --- |
| Neither restarted | 0 | 0 | 0 | Both two-word loops end at the same address. |
| Deliberate PC offset | 1 | 1 | 1 | A forced jump on stopped SM0 must make the two addresses differ. |
| Only SM0 restarted | 0 | 0 | 1 | Equal PCs fit advancement on the restart clock. A one indicates an odd issue difference. |
| Only SM1 restarted | 0 | 0 | 1 | Swap the two machines to expose asymmetric behaviour. |
| Delay held | 0 | 0 | 0 | With no intervening instruction the next tick still belongs to the first NOP's delay. PC remains on the second word. |
| Delay cleared | 1 | 1 | 1 | Restart clears the countdown. The second NOP executes and wraps to the first word. |
| NOP during delay | 0 | 1 | 0 | D2 bit 5 preserves the old countdown on successful direct NOP. The queued host path clears it when loading the instruction. |

Both isolated restarts left the PCs different. Relative to the running
control this detects an **odd number of missed issues**, which might be
one. Losing any even number would also give equal PCs. This is a PC test. It does not measure a FIFO pop. The
second probe requests a divider near 60,000 and disables processor
interrupts around two control writes. Its controls check the PC outcomes,
not the number of system clocks between the writes. The result distinguishes
a delay long enough to block the second word from one that disappears. It
cannot establish the exact remaining count. The NOP's own delay field is
zero. For nonzero injected delays and issue latency see
[the separate timing and interruption probes](README.md#optional-interruption-tests).

## Check the chip without a Pico

[The digital tests](check_timing_pair.py) encode the same operations
independently on the register bus. They run two-word programs at offsets
0 and 30, each with four pause schedules. The restart test exercises both
phases before and after the control write. The stopped-delay case uses a
divider of exactly 60,000 and gaps of 0, 19, 51 and 3 core clocks. It also
reads DBG_STATE to check the exact countdown before and after each pulse.
These are deterministic schedules independent of MicroPython execution time.

A further digital control places a **blocking** PULL with one word ready
on the restart edge. The chip should read the word, advance one instruction
and leave OSR equal to one. The count should be 32 after restart or zero
without it. This control is separate from the original RP2040 parity probe.

Use the development environment with Git, Verilator, Python and pytest.
Set `PICO_TIMING_SOURCES` to the same source folder if using the alternate
input above. A staged D2 chip can be reused by setting `chip` to it and
skipping the staging command.

```sh
d="$PWD/experiments/design3/pico"
chip="$(mktemp -d)/d2"
python3 -B "$d/../stage.py" --variant d2 "$chip"
make -C "$chip/verif/replay"
export PYTHONPATH="$d:$chip/sw:$chip/verif/replay"
python3 -B -m pytest -q -s -p recorder "$d/check_timing_pair.py"
```

The first two checks use synthetic logs and a simulated serial connection.
They never open a board. The hardware comparisons use the staged D2
model and replay executable. They are separate from the earlier
[102-check run](README.md#repeat-on-the-host).

## Recorded D2 replay

On 22 December the seven checks passed against D2 source
`3e76f18373550e7f4598937064d26abf276e0f7a`. Five model instances and
their RTL copies agreed on all **6,610 core clocks**. The direct issue
run kept 31 ticks after the interrupted NOP, dropping to 30 after the
next pulse. The queued runs cleared the remaining delay. Both machines
advanced in the single-restart trials. Both digital blocking PULL controls
read the waiting word and distinguished OSR counts 0 and 32.
The figures below count only that digital run. The physical readings are above.

| Check | Instances | Replay clocks |
| --- | ---: | ---: |
| Parser and simulated transfer | 0 | 0 |
| Joint questions, reset options | 1 | 2,157 |
| Joint questions, only bit 2 | 1 | 2,158 |
| Joint questions, only bit 5 | 1 | 2,158 |
| Blocking PULL, reset options | 1 | 68 |
| Blocking PULL, only bit 5 | 1 | 69 |
