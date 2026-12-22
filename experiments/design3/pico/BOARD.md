# Check a Pico in one command

Use a freshly booted **RP2040** running MicroPython with Thumb inline
assembly, a USB data cable and a host with Python 3 and `mpremote`.
Choose a spare board. The command soft-resets the interpreter between
tests, occupies **all of PIO0**, replaces instruction slots 0–17
and changes PIO0 registers and queues. It leaves GPIO muxes alone.
No jumper, SDK, simulator or chip build is needed. Start with PIO0 unused
and power cycle before returning the board to other work.

From the repository root, substitute the serial port and a **new** folder.

```sh
python3 experiments/design3/pico/probe.py --port /dev/ttyACM0 pico-run-01
```

The [launcher](probe.py) runs four non-driving probes on one connection.
It saves the exact board files, unedited stdout in `raw.txt`, diagnostics
in `stderr.txt`, the process exit status and file digests. The first lines
of the transcript record the chip ID, CPU clock, board and firmware.
An existing folder is never overwritten. To check saved data offline,
use `python3 experiments/design3/pico/probe.py --check pico-run-01`.

For [stalled instructions and EXEC](README.md#optional-interruption-tests),
add `--interruptions` to the capture command. This also works without
the build tools. The separate [physical feedback check](README.md#optional-physical-feedback-check)
actively drives a selected isolated GPIO. It never runs in this command.

**No new Pico reading is claimed here.** The table gives design predictions.
The host checks 416 observations and 16 timing rounds. Exit 0 means all
416 match and the timing comparison was calibrated. Exit 1 means at least
one difference. Exit 2 means an invalid, incomplete or unstable capture.
Both timing outcomes below are reported separately. Keep the entire folder
even if a check fails. File digests detect accidental edits and cannot
prove where data originated.

| Question | What to look for in the numbered rows, in hexadecimal |
| --- | --- |
| Did inline gating work? | `outside-mask` is `060a` even though enable bit 2 is outside a two-pin window. `sel00`–`sel31` must all return the background `30` after release. A zero enable should reveal a competing writer without turning off output drivers. |
| Which writes persist? | `hold-set` and `hold-mov` give `01` and `02`. `hold-dirs` gives `0201`, then `release-dirs` gives `0301`. The high byte is directions. `switch-plane` gives `0103` if levels and directions share one retained write. |
| What ends a claim? | `disabled` and `reenabled` retain `20`. `restart-active` reveals `30`. Without a competing writer the latch remains at `02` after restart until another write gives `03`. `remap` and `set-remap` give `a6` and `d0` if the held data follow the current mapping. |
| Which side-set wins? | `side-suppressed` and `side-priority` give `03` and `02`. During WAIT, `stall-side` gives `03`. After release `after-side` returns to `02`. |
| When does a forced word execute? | `forced00` and `forced31` both leave `01` with PCs `0704`. A second result of `02` indicates the delay counted. The separate counter reports equal offset to IRQ_FORCE or a one-clock lag. Each added NOP must add one count in all 16 rounds. |
| What happens across a shift threshold? | `left-y` gives `7800` and `right-y` gives `12` when the 32-bit word runs out. `early-y` gives `45` when crossing threshold 16. PULL replaces a partial word with `55667788`. IFEMPTY retains the residue. A fresh full word remains `55667788`. |
| What happens on a simultaneous IRQ? | All `tie-*` rows end in `ff` if set wins. A host clear loses against continuous SET, leaving the observer at PC 1. A host force wins against continuous CLEAR, sending it to PC 3. Check the idle and host-only controls first. |

The [full matrix](README.md#unresolved-questions-and-controls) also explains
reserved operations, STATUS, FIFO joins, count limits and index aliases.
A result on a reserved encoding characterizes the sampled device only.
The optional interruption check adds 62 observations for a total of 478.
It asks which stalled, delayed and EXEC instructions survive a host write.
Two predictions differ on 21 rows. If neither matches all 62, the reader shows both
predictions and the observations for affected rows and returns 1.
The separate [side-set and branch probe](README.md#side-set-and-branch-interactions)
checks simultaneous direction and data writes and branches during EXEC.
The [FIFO debug probe](README.md#does-a-nonblocking-pull-set-txstall) compares
an empty nonblocking PULL with a blocking wait and a MOV from X.
[Two separate timing probes](TIMING.md) compare stopped program counters
after a single-machine restart and after a NOP interrupts a delay.
[Actual layered video](README.md#repeat-the-actual-line-on-a-pico) needs the
pinned program files and runs separately.
