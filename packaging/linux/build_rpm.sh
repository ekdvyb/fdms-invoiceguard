#!/bin/bash
# Builds dist/fdms-invoiceguard-<ver>.noarch.rpm  (Fedora 38+, RHEL/Rocky/Alma 9 with EPEL for python3-pyodbc)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; VER="${VERSION:-4.7}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
bash "$ROOT/packaging/linux/stage.sh" "$T/root"
rm -f "$T/root/usr/share/doc/fdms-invoiceguard/.keep"
mkdir -p "$T"/{SOURCES,SPECS,BUILD,RPMS,SRPMS} "$ROOT/dist"
tar -C "$T/root" --owner=0 --group=0 -czf "$T/SOURCES/fdms-invoiceguard-root.tar.gz" .
cp "$ROOT/packaging/linux/fdms-invoiceguard.spec" "$T/SPECS/"
rpmbuild -bb --define "_topdir $T" --define "ver $VER" "$T/SPECS/fdms-invoiceguard.spec"
# rpmbuild always appends "-<release>" to the filename. Copy it out under the
# plain version so the download matches the app version shown in the UI.
for f in "$T"/RPMS/noarch/*.rpm; do
  cp "$f" "$ROOT/dist/fdms-invoiceguard-${VER}.noarch.rpm"
done
