#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=${1:?fresh worktree}
python3 -B "$here/../design3/stage.py" --variant c2 "$dest"
test "$(git -C "$dest" write-tree)" = 4554bf95e7af444c3c9e2fb0c3a733d116287b75
git -C "$dest" apply --index --whitespace=error "$here/banks.patch"
tree=$(git -C "$dest" write-tree)
test "$tree" = e8fb40589b9d9ffc04552739a46baf6fb07f75fb
echo "Wide tree $tree"
git -C "$dest" apply --index --whitespace=error "$here/dev4.patch"
tree=$(git -C "$dest" write-tree)
test "$tree" = 14c0705333e45c4cbb6fddd1404e6994278dc6c9
# The C2 index is assembled independently of this branch's working tree.
# Apply the timing setup recorder (92d4f51b) to its repair plugin too.
git -C "$dest" apply --index --whitespace=error "$here/corner.patch"
tree=$(git -C "$dest" write-tree)
test "$tree" = 4cd939ad898078e0e3520bc2383128ce42401186
echo "dev4 tree $tree"
