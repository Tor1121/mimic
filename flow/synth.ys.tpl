# Quick synthesis for area and gate-count estimates (not the sign-off flow;
# that is LibreLane via the Tiny Tapeout GitHub action).
read_liberty -lib @LIB@
read_verilog -DMIMIC_IHP_CELLS -I@SRC@ @CHPARAM_DEFS@ @FILES@
chparam @CHPARAMS@ @TOP@
hierarchy -check -top @TOP@
synth -top @TOP@ @FLATTEN@
opt -purge
dfflibmap -liberty @LIB@
techmap -map @LATCHMAP@
simplemap
abc -liberty @LIB@
opt_clean -purge
tee -o @OUT@.stat stat -liberty @LIB@
