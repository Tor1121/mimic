# Taking a software test to the pins

The original software tests can write a register in one model clock.
A board cannot. These checks ask whether the same chip can produce
the same output and enable bits after an SPI host loads it. The test
programs and their original checks stay untouched.

1. Run the 67 tests in [the manifest](manifest.json) with the existing
   Verilog replay. The wrapper saves the actual clocks only when the
   replay succeeds. A test can run more than one chip. Each row selects
   one of its recordings by SHA-256.
2. Use the host library to make the same register transactions through
   the first write that enables a machine. Run the model for the extra
   clocks that the serial link needs. For some programs the free-running
   divider would start at a different phase. Here a host wait before
   the enable command puts it back in phase.
3. From the enable write up to the next register transaction or the
   end of the recording, require the original and newly programmed
   models to agree. Check every output bit that reaches a protocol pin
   and all eight output enables. The SPI reply replaces bit 11, so the
   comparison masks that bit. For three cases that use host inputs,
   count the possible SPI clock rises. At most one rise between long
   deselections rules out sending even one byte by mistake.
4. Apply those inputs to the whole chip through the pins, starting
   each case with reset. The checker samples the outputs one picosecond
   before the next rising edge. It also checks the number of clocks.
   Two negative controls change the expected output or the expected
   enable for one clock each. Both must fail at that clock.

The simulated clock period is 20,834 ps. Data leads each sampling
edge by 5,000 ps. SPI runs at one eighth of the chip clock. The
recordings preserve the number of chip clocks, so a program set up
for another clock runs at a different bit rate. A pass here establishes
pin behaviour over the selected interval. It says nothing about the
program after the next host command or the electrical interface.

## Reproduce

Use the two-feature design, including the newer tests in `9c0d8b7`,
in a separate directory. The Python
dependencies, protocol decoders and PDK are the same as for the
[other experiments](../README.md). Set `chip` to the absolute
path of a new worktree and `work` to a fresh directory with room
for the simulation files. Start at this repository's root.

```sh
lab="$PWD/experiments/design2/pin_replay"
ref="$PDK_ROOT/ihp-sg13cmos5l/libs.ref"
python3 "$lab/../routed.py" "$chip-original"
git worktree add --detach "$chip" 9c0d8b7
git -C "$chip-original" diff --cached --full-index --binary | git -C "$chip" apply --index
test "$(git -C "$chip" write-tree)" = 0a0f3b8ecf2d76d953cddca8c3af1c8593152721
make -C "$chip/verif/replay"
mkdir -p "$work/rtl" "$work/negative"
cd "$work"
"$lab/rerun.sh" "$chip" "$lab/manifest.json"
cd rtl
PYTHONPATH="$chip/sw" python3 "$lab/vectors.py" ../streams
"$lab/rtl.sh" "$chip" "$ref"
cd ../negative
ulimit -c 0
python3 "$lab/negative.py" ../rtl
```

The first run uses a two-state simulator and the library SRAM model.
To use a four-state simulator for a second check, run in another
fresh directory. The four indexes below exercise lending the host
pins and writing four bits at once.

```sh
mkdir "$work/four"
cd "$work/four"
PYTHONPATH="$chip/sw" python3 "$lab/vectors.py" ../streams --indexes 3 11 31 32
"$lab/driver.sh" "$chip" "$ref" rtl
```
