#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(realpath "$(dirname "$0")")
chip=$(realpath "$1")
mkdir "$2"
cd "$2"
export PYTHONPATH="$here/../design3/overlap:$here/../..:$chip/sw:$chip/sw/tests:$chip/verif/replay"
export REPLAY_SIM=$PWD/record SIM="$chip/verif/replay/obj_dir/Vreplay_top"
cat >record <<'SH'
#!/usr/bin/env bash
set -eo pipefail
tee job.bin | "$SIM"
SH
chmod +x record
REPLAY_LOG=$PWD/test.tsv python3 -B -m pytest -q -s -p recorder "$here/check_forward.py::test_release[clean-333]"
python3 - <<'PY'
from pathlib import Path
data=Path("job.bin").read_bytes()
assert len(data) == 16*int(Path("test.tsv").read_text().split("\t")[2])
with open("job.hex","x") as f:
    for n in range(0,len(data),16):
        print(data[n:n+16][::-1].hex(), file=f)
PY
iverilog -g2012 -s coincident -I"$chip/src" -o job.vvp "$here/coincident.sv" \
    "$chip/verif/replay/replay_top.v" "$chip"/src/mimic_{core,sm,fifo,cfg,seq,crc,mrx,store}.v
vvp job.vvp
sha256sum job.bin
