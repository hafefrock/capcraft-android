#!/usr/bin/env bash
# Fetches crates/concat-core from the upstream Concat release this tree is
# built on (see NOTICE), when it is not already in src/crates/.
#
#   scripts/fetch-concat-core.sh
#
# concat-core is std-only and the vocabulary every other crate speaks. It is
# pinned to the tag below, the version in Cargo.toml's [workspace.package].
set -euo pipefail

tag=v0.2.8
workspace=$(cd "$(dirname "$0")/.." && pwd)
dest=$workspace/crates/concat-core

if [ -f "$dest/Cargo.toml" ]; then
  echo "concat-core already in $dest"
  exit 0
fi

mkdir -p "$dest"
curl -fsSL --retry 5 --retry-all-errors \
  "https://codeload.github.com/jub0t/Concat/tar.gz/refs/tags/$tag" \
  | tar -xz -C "$dest" --strip-components=4 --wildcards '*/src/crates/concat-core/*'

[ -f "$dest/Cargo.toml" ] || { echo "concat-core was not in the $tag archive" >&2; exit 1; }
echo "concat-core $tag is in $dest"
