#!/bin/bash
# Assemble the release assets that CI does not build from source code:
# source zip and checksums. Version comes from the tag or VERSION env var;
# the Windows/Linux packages are built by their own scripts/CI jobs.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VER="${VERSION:-$(git -C "$ROOT" describe --tags --abbrev=0 2>/dev/null | sed 's/^v//')}"
[ -n "$VER" ] || { echo "Set VERSION=4.2.1" >&2; exit 1; }
OUT="$ROOT/dist/release"
mkdir -p "$OUT"

# Source snapshot: tracked tree only, no .git/dist/secrets.
git -C "$ROOT" archive --format=zip -o "$OUT/FDMS_InvoiceGuard_v${VER}_source.zip" HEAD

# Checksums for whatever is in the release folder (packages included if built).
(cd "$OUT" && sha256sum ./* > SHA256SUMS)
echo "Release assets in $OUT:"
ls -lh "$OUT"
