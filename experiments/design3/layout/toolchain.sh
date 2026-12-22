#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Source only from the experiment's build and readback scripts.
layout_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
read -r pdk_ref image_id manifest < <(python3 -B "$layout_dir/dev4.py" pins)
image="ghcr.io/librelane/librelane@$manifest"
id="$image_id"

check_dev4() {
    local evidence=$1
    if ! docker image inspect "$image_id" >/dev/null 2>&1; then docker pull "$image"; fi
    docker image inspect --format '{{.Id}}' "$image_id" | tee "$evidence/image.txt"
    test "$(cat "$evidence/image.txt")" = "$image_id"
    docker run --rm --network none "$image_id" python3 -c '
from importlib.resources import files
from librelane import __version__
import yaml
pdk = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
print(__version__, pdk)
' > "$evidence/selection.txt"
    test "$(cat "$evidence/selection.txt")" = "3.1.0.dev4 $pdk_ref"
    python3 -B "$layout_dir/dev4.py" kit "${PDK_ROOT:?}" > "$evidence/kit.json"
}
