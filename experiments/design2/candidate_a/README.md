# Check candidate A

**Use the staged files to build the two-feature chip.** The project
checkout keeps the control under `src/`. The experiment stores the
changes as patches so each can be tried alone. Use a full clone with
`e25d5a3` available and new directories outside the checkout.

```sh
lab="$PWD/experiments/design2"
a="$lab/candidate_a"
control="$PWD/../control"
trial="$PWD/../trial"
python3 "$a/stage.py" --control "$control"
python3 "$a/stage.py" "$trial"
git -C "$trial" diff --cached --stat
git -C "$trial" write-tree --prefix=src/
```

The last line must give `9ee3be291a15e3c1265f8ba729b41dde86263eca`.
[The manifest](identity.json) pins both complete trees and the
SHA-256 of the checked patch. These commands create detached worktrees.
They move no branch. Run the software tests in the trial worktree.
The existing build-of-record test reads `HEAD:src` there, which is the
control. It cannot certify the physical build of the candidate.

For the physical results, reproduce the [two passes](../reserve/README.md#routing-the-two-feature-candidate-with-the-same-hold-target)
at each density. The second uses the output of the first to choose
delay cells. A single ordinary build stops after the first pass.

## Check the archived cable trial

The [receipt](cable.json) ties the hardware source to the 13 file
fingerprints in the trial log added at `e25d5a3`. The log kept only
the first 16 hexadecimal digits for each file. Count a line ending
on the machine that loaded the files as two bytes, CR then LF.

```sh
python3 "$a/cable.py"
python3 "$lab/test_cable.py"
```

To read each original file again, also fetch the board commit if it
is absent. Run the staging commands first. The script compares all ten
shared files with the tested candidate and all thirteen with the
log. The remaining three are board scripts.

```sh
git cat-file -e '33cdce2e^{commit}' || git fetch origin exp/design2-fpga
python3 "$a/cable.py" --collect | diff -u "$a/cable.json" -
```

**What I did not check.** The recording gives only a sample of the
individual replies in the long run. The board test used a cable for
Ethernet and a separate run for USB. It says nothing about two buses
running at once or the electrical behaviour of a manufactured chip.
