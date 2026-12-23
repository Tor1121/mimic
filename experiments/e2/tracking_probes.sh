#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(realpath "$(dirname "$0")")
chip=$(realpath "${1:?base}")
fw=$(realpath "${2:?tracking}")
mkdir "${3:?fresh evidence directory}"
out=$(realpath "$3")
export PYTHONDONTWRITEBYTECODE=1 E2_PRIMARY_ONLY=0
export PYTHONPATH="$here:$here/../design3/overlap:$here/../..:$fw/sw:$fw/sw/tests:$chip/verif/replay"
export REPLAY_SIM=$out/capture SIM="$chip/verif/replay/obj_dir/Vreplay_top"
cat >"$REPLAY_SIM" <<'SH'
#!/usr/bin/env bash
set -eo pipefail
tee job.bin | "$SIM"
SH
chmod +x "$REPLAY_SIM"
for form in flop latch; do
    defines=()
    if [[ "$form" == latch ]]; then defines=(-DE2_LATCH_TRACE); fi
    iverilog -g2012 -s coincident "${defines[@]}" -I"$chip/src" -o "$out/$form.vvp" \
        "$here/coincident.sv" "$chip/verif/replay/replay_top.v" \
        "$chip"/src/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store}.v
done
for E2_RATE in 0 -2500 2500; do
    case "$E2_RATE" in
        0) E2_PHASE=1 ;;
        -2500) E2_PHASE=23 ;;
        2500) E2_PHASE=9 ;;
    esac
    for E2_FAULT in clean eth usb both; do
        export E2_FAULT E2_PHASE E2_RATE
        trial=$out/$E2_RATE-$E2_FAULT
        mkdir "$trial"
        cd "$trial"
        REPLAY_LOG=$PWD/test.tsv python3 -B -m pytest -q -s -p no:cacheprovider -p recorder "$here/check_probe.py"
        python3 -B - <<'PY'
from pathlib import Path
rows = Path("job.bin").read_bytes()
assert len(rows) == 16*int(Path("test.tsv").read_text().split("\t")[2])
with open("job.hex", "x") as f:
    for n in range(0, len(rows), 16):
        print(rows[n:n+16][::-1].hex(), file=f)
PY
        vvp "$out/flop.vvp" | tee flop.log
        mv shifts.txt flop.txt
        vvp "$out/latch.vvp" | tee latch.log
        cmp flop.txt shifts.txt
    done
done
python3 -B "$here/tracking_probes.py" "$fw" "$out" | tee "$out/probes.json"
