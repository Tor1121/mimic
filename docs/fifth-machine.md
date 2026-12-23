# A fifth machine at 48 MHz

## 2026-12-23 UTC — first pass

Started exp/fifth from exp/design3 25a1fff. Every chip is a fresh archive
of main d369219. [Patch hashes](../experiments/fifth/patches.sha256) are checked before staging. All work is local to this computer.
The existing full fifth is design2/fifth.patch. Each five-machine run also
uses design2/timing/edge.patch. Its AvoidSRAM step runs inside RepairRouting
**after** global routing, so the first congestion table cannot measure its
effect. The control uses main's circuit without either patch.

Resources at entry were 30 GiB available disk, 16 GiB memory limit, no swap,
four CPUs. Limit each run to two threads and two flow jobs.
The cached image was rc1. The local storage driver exhausted disk copying the
dev4 image for two containers before either flow started. Recovered space
by dropping the newly pulled copy and downloaded PDK archives. Switched to
one unpacked image, shared read-only. Verify registry index, linux/amd64
manifest, config and layers by digest. Use dev4 at 3791c57, including
flow.patch and its verified PDK 89d42ee6. Keep the raw overlap hard stop
and require the additional geometry check for signoff. No trimmed LEF.

### Tests before changes

The SPI storage test passed the old full contract. Against the same full
RTL the shared contract failed on 32 zero instructions instead of SM3's
program, and the compact contract failed because the host accepted a fifth
word. Commit 3b76318 records the tests before either design change.

* Shared has independent PCs, registers, FIFOs and pin mapping. Either
  instruction write mask selects the same bank. Loading SM3, even through
  the store, changes SM4's code too. They cannot hold separate 32-word
  programs. A second read mux still has to reach all 512 bits.
* Compact keeps four private instructions and two 32-bit words per FIFO
  (four joined). Higher addresses fetch JMP 0 and have no storage. The
  host rejects loads beyond word three. This saves 448 instruction bits
  and 128 FIFO bits versus full, and shortens the fetch mux.
* All three use the original opt-in register and leave the store and
  short SPI status byte four-wide. The fifth uses the full register port.
  Reset detaches it.

### Pin experiment

One scene change for five separate MIDI instruments on channel 1. Each
port gets its own unmodified uart_tx instance and FIFO, so one instrument
can stall or be reprogrammed without repacking any other stream. All must
start on the same tick. The host queues two bytes per port before the start
and never refills. With the clock rounded to 20.834 ns for simulation, divider
192 and eight ticks per bit give 31.25 kbaud within 32 ppm. Five independent
external UART receivers (version 0.1.4) decoded the following hex bytes
at the RTL pins. The test separately checks common start time and pad enable.

| Machine configuration | Cable 1 | Cable 2 | Cable 3 | Cable 4 | Cable 5 |
|---|---|---|---|---|---|
| Main | c000 | c00c | c021 | c034 | idle |
| Full | c000 | c00c | c021 | c034 | c051 |
| Shared | c000 | c00c | c021 | c034 | c051 |
| Compact | c000 | c00c | c021 | c034 | c051 |

Shared loaded the UART program only through SM3. Each copy of this program
consumes one machine and drives one pin, so four cannot operate five such
ports concurrently. This claim is specific to independent FIFO-fed UART
instances. A custom bit-sliced program could replay a prepared waveform.
This simulation says nothing about the board's analog MIDI interface.

### Reproduction

Use the staging environment with a writable HOME.
The tools checkout must contain a329b99. With TT, PDK_ROOT and IMAGE_DIR
set to absolute paths, expand the four verified dev4 PDK archives under
PDK_ROOT. From the repository root run the following with a new work area.

```sh
lab=$PWD/experiments/fifth
for shape in control full shared compact; do
    bash "$lab/stage.sh" "$work/$shape" "$shape"
done
(cd "$IMAGE_DIR" && bash "$lab/image.sh" "$work/control/experiments/two_crc/dev4/toolchain.sh")
for shape in control full shared compact; do
    bash "$lab/measure.sh" "$work/$shape"
    python3 -B "$lab/report.py" "$work/$shape"
done
```

With the simulator and peer dependencies from the test imports installed, run
`SHAPE=$shape PYTHONPATH=$lab make -f ports.mk COCOTB_TEST_MODULES=midi` from each
staged test directory. Run with `COCOTB_TEST_MODULES=check` for the three
fifth machines. Run `bash "$lab/legacy.sh" "$work/control" "$work/$shape"`
to compare a candidate against the unmodified main reference model.

Rank by Metal3 overflow, then demand. Resume only the winner with
`bash "$lab/measure.sh" "$work/$winner" detail` from the saved global
state. Count completed DRT-0199 reports per routing invocation. Stop at
15 consecutive measured rounds without a new low while violations remain.
Skipped iterations do not count. A new route resets the counter.

### Measurements in progress

The pinned 3.1.0.dev4 run kept the supplied macro LEF read-only and both
supply nets passed the check after stripe extension on every shape.
At a common request of 40%, the placer increased the initial target as
shown. The area below is the synthesis report in square micrometres.

| Shape | Synthesis instances | Area | Initial density |
|---|---:|---:|---:|
| Main | 29,735 | 455,568.66 | 46% |
| Full | 36,348 | 551,833.28 | 55% |
| Shared | 35,585 | 536,721.41 | 54% |
| Compact | 35,082 | 526,193.01 | 53% |

The short four-seed legacy run on full missed a coverage threshold
(15 host page requests, required more than 20). Rerunning with the
default 20 seeds. The storage contracts passed on the intended RTL.

Unchecked so far are final congestion, full compatibility, detailed
routing, extracted timing and signoff.
