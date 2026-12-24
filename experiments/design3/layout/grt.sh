#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run one diagnostic stage on the same 49% E1 placement. No signoff shortcut.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$(realpath "${1:?prepared E1 directory}")
choice=${2:?base, ndr-none, iters5, iters10 or original}
source "$here/toolchain.sh"
cd "$work/chip"
test "$(cat ../evidence/variant.txt)" = e1
sha256sum --quiet --check ../evidence/source.sha256
cmp src/config_merged.json ../evidence/config_merged.json
python3 -B "$here/dev4.py" config src/config_merged.json
python3 -B - "$here" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import dev4
import grt_profile
p=Path("../evidence")
doc=dev4.load(p/"identity.json")["variants"]["e1"]
config=dev4.load(p/"config_merged.json")
if config["PL_TARGET_DENSITY_PCT"]!=49 or grt_profile.identify(config)!="original":
    raise ValueError("Expected an original E1 placement request at 49 percent")
if [s.split()[-1] for s in (p/"stage.txt").read_text().splitlines()][-2:]!=[doc["tree"],doc["src"]]:
    raise ValueError("Different E1 circuit")
if dev4.load(p/"flow-inputs.json")!=dev4.fingerprint(Path(".")):
    raise ValueError("Changed flow inputs")
PY
test -s "${PDK_ROOT:?use dev4}/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
case "$choice" in
    base)
        config=src/config_merged.json
        flags=(--to OpenROAD.DetailedPlacement)
        ;;
    iters5|ndr-none)
        # Every enabled step through detailed placement ran in base.
        state=(runs/base/[0-9]*-openroad-detailedplacement/state_out.json)
        flags=(--from OpenROAD.CTS --to OpenROAD.GlobalRouting)
        ;;
    iters10|original)
        # GRT_OVERFLOW_ITERS first affects global_route. Give 5, 10 and 50
        # the same placed database, clock tree, SDC and resizer result.
        state=(runs/iters5/[0-9]*-openroad-globalrouting/state_in.json)
        flags=(--from OpenROAD.GlobalRouting --to OpenROAD.GlobalRouting)
        ;;
    *) echo "Unknown router setting" >&2;exit 1 ;;
esac
dir="$PWD/runs/$choice"
test ! -e "$dir"
mkdir -p runs
if [[ "$choice" != base ]]; then
    test "${#state[@]}" = 1
    test -s "${state[0]}"
    test "$(cat "runs/base.exit")" = 0
    config="src/config_$choice.json"
    python3 -B "$here/grt_profile.py" set src/config_merged.json "$choice" --out "$config"
    python3 -B "$here/dev4.py" config "$config"
    flags+=(--with-initial-state "$PWD/${state[0]}")
    sha256sum "${state[0]}" > "$dir.input"
fi

# Use the standard pinned image. On a space-constrained host an existing
# container can hold the unpacked dev4 tools, for these diagnostics only.
if [[ -n "${GRT_CONTAINER:-}" ]]; then
    invoke=(docker exec -w "$PWD" "$GRT_CONTAINER")
else
    check_dev4 ../evidence
    invoke=(docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" "$id")
fi
"${invoke[@]}" python3 -c '
from librelane import __version__
from importlib.resources import files
from pathlib import Path
import hashlib,sys,yaml
assert __version__=="3.1.0.dev4"
assert yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]==sys.argv[2]
kit=Path(sys.argv[1])/"ihp-sg13cmos5l"
lef=kit/"libs.ref/sg13cmos5l_sram/lef/RM_IHPSG13_1P_1024x16_c2_bm_bist.lef"
assert hashlib.sha256(lef.read_bytes()).hexdigest()=="a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a"
print(__version__,sys.argv[2],lef)
' "$PDK_ROOT" "$pdk_ref" | tee "$dir.kit"
mkdir "$dir"
date -u +%FT%TZ > "$dir.start"
rc=0
"${invoke[@]}" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag "$choice" --force-run-dir "runs/$choice" --hide-progress-bar -j 4 "$config" \
    "${flags[@]}" > "$dir.log" 2>&1 || rc=$?
date -u +%FT%TZ > "$dir.end"
echo "$rc" > "$dir.exit"
tail -n 20 "$dir.log"
test "$rc" = 0 || exit "$rc"
selected=$(python3 -B "$here/grt_profile.py" resolved "$dir/resolved.json")
if [[ "$choice" == base ]]; then test "$selected" = original;else test "$selected" = "$choice";fi
sha256sum --quiet --check ../evidence/source.sha256
