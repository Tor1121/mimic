#!/bin/sh
# Run from verif/real. Use a fresh external directory for every experiment.
set -eu
root=${1:?supply an external directory}
: "${PIO_EXAMPLES:?set the path to the example pio directory}"
python3 fetch.py "$root"
if test -e "$root/work"; then
    echo "Choose a fresh directory to avoid stale cached results." >&2
    exit 1
fi
make
set -- uart midi lin modbus spi i2c ps2 can dmx512 dsi dali am230x caliper em4100 rc5 rc6 nec sirc dcf77 cec tdm_audio xy2-100 maple_bus vpw usb_power_delivery flexray gpib usb onewire sent qi wiegand
python3 prepare.py "$root" "$@" mdio
python3 play.py "$root" "$@"
python3 management.py "$root"
python3 judge.py "$root"
python3 score.py "$root" > "$root/results.tsv"
python3 damage.py "$root" "$root/results.tsv" > "$root/damage.tsv"
python3 evidence.py "$root" "$root/results.tsv" > "$root/wire.tsv"
for name in results damage wire; do
    diff -q "$name.tsv" "$root/$name.tsv"
done
python3 retry.py "$root" am230x caliper spi uart wiegand usb_power_delivery > "$root/second.tsv"
diff -q second.tsv "$root/second.tsv"
python3 spot.py "$root"
python3 verify.py "$root"
python3 picture.py "$root" > "$root/real-recordings.svg"
diff -q ../../docs/real-recordings.svg "$root/real-recordings.svg"
