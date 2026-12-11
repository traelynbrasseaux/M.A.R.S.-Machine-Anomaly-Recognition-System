#!/bin/sh
# Assemble the deployable site in _site/ at the repo root: the files in site/ plus the
# README figures from docs/img, so a figure rebuilt with make_figures.py shows up on the
# site at the next deploy without a second copy to keep in sync.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
out="$root/_site"

rm -rf "$out"
mkdir -p "$out/img"
cp -R "$here/." "$out/"
rm -rf "$out/build.sh" "$out/README.md" "$out/tools"
cp "$root"/docs/img/*.png "$out/img/"

echo "Site assembled in $out"
