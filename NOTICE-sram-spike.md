# Experiment branch `exp/sram-spike`: what is not this project's work

This branch is a trial build and is not meant to be merged. It asks one
question: does the chip of `main` still build with one of IHP's SRAM
macros in its block? Every check of the build runs as it does on `main`;
none is switched off or changed.

Copied, unchanged, from
[kdp1965/ihp-um-janestreet-prism](https://github.com/kdp1965/ihp-um-janestreet-prism)
(commit 05a68dc, Apache License 2.0), another entry to the same
competition, whose build steps for SRAM power on this process several
entries use:

| File here | What it is |
| --- | --- |
| `odb_stripes.py` | Draws the tile's Metal4 power stripes across a macro's power columns |
| the class `ExtendPowerStripes` in `librelane_plugin_mimic_sram.py` | The LibreLane step that runs it |
| `src/pdn_cfg.tcl` | The power-grid script that step expects |

The macro settings in `src/config.json` (stripe pitch and offset, the
macro's position on the stripe grid, the power connections) follow that
repository's and Tiny Tapeout's own SRAM example
([urish/ttihp-sram-test](https://github.com/urish/ttihp-sram-test), Apache
License 2.0). The macro itself is IHP's, from the open PDK.

`src/mimic_scratch.v` and the empty module that names the macro's ports
are this project's.
