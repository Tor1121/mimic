#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Use the supplied precheck environment, with the pinned dev4 image's CLI.
# The container must have the same trial chip path and read-only PDK mount.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
layout=$here/../design3/layout
source "$layout/toolchain.sh"
work=$(realpath "${1:?trial}")
export E2_CONTAINER=${2:?running dev4 container}
export PDK=ihp-sg13cmos5l PYTHONDONTWRITEBYTECODE=1
chip=$work/chip
final=$chip/runs/wokwi/final
out=$work/evidence/precheck
bundle=$chip/submission
test "$(docker inspect --format '{{.Image}}' "$E2_CONTAINER")" = "$image_id"
test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$E2_CONTAINER")" = none
test -s "${PDK_ROOT:?}/$PDK/libs.tech/librelane/config.tcl"
mkdir "$out" "$bundle" "$out/bin"
cat >"$out/bin/klayout" <<'SH'
#!/usr/bin/env bash
set -eu
exec docker exec -w "$PWD" -e PDK_ROOT="$PDK_ROOT" -e PDK="$PDK" "$E2_CONTAINER" klayout "$@"
SH
chmod +x "$out/bin/klayout"
export PATH="$out/bin:$PATH"
klayout_version=$(cd "$chip" && klayout -v)
echo "$klayout_version" | tee "$out/version.txt"
test "$klayout_version" = 'KLayout 0.30.12'
top=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["DESIGN_NAME"])' "$chip/runs/wokwi/resolved.json")
cp "$chip/info.yaml" "$bundle"
cp "$final/gds/$top.gds" "$final/lef/$top.lef" "$bundle"
cp "$final/nl/$top.nl.v" "$bundle/$top.v"
sha256sum "$bundle/"* >"$out/submission.sha256"
cd "$chip/tt/precheck"
mkdir -p reports
test ! -e reports/results.xml
rc=0
python3 -B precheck.py --gds "$bundle/$top.gds" --tech "$PDK" >"$out/precheck.log" 2>&1 || rc=$?
cp reports/results.* "$out"
test "$rc" = 0
sha256sum -c "$out/submission.sha256"
cmp "$bundle/$top.gds" "$final/gds/$top.gds"
cmp "$bundle/$top.lef" "$final/lef/$top.lef"
cmp "$bundle/$top.v" "$final/nl/$top.nl.v"
python3 -B "$layout/prechecks.py" "$out/results.xml" | tee "$out/names.json"
