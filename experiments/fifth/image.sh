#!/usr/bin/env bash
# Materialize the pinned image once on machines with a copying storage driver.
set -euo pipefail
source "${1:?path to dev4/toolchain.sh}"
mkdir rootfs
repo=${image%@*}
repo=${repo#*/}
registry=https://ghcr.io/v2/$repo
get() {
    local token
    token=$(curl -fsSL "https://ghcr.io/token?scope=repository:$repo:pull&service=ghcr.io" | jq -er .token)
    curl --retry 3 -fsSL -H "Authorization: Bearer $token" -H "Accept: application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json" "$registry/$1/$2" -o "$3"
    echo "${2#sha256:}  $3" | sha256sum -c -
}
get manifests "${image##*@}" image.index
get manifests "$(jq -er '.manifests[]|select(.platform.architecture=="amd64" and .platform.os=="linux").digest' image.index)" manifest
test "$(jq -r .config.digest manifest)" = "$image_id"
get blobs "$image_id" image.json
for layer in $(jq -r '.layers[].digest' manifest); do
    get blobs "$layer" layer.tar.gz
    # Layer two replaces a read-only package from layer one.
    if [[ -d rootfs/nix/store ]]; then
        chmod -R u+w rootfs/nix/store/*-sudo-1.9.17p2
    fi
    tar --no-same-owner -xf layer.tar.gz -C rootfs
done
