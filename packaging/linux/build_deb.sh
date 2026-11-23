#!/bin/bash
# Builds dist/fdms-invoiceguard_<ver>_all.deb  (architecture independent; works on Debian 12+/Ubuntu 22.04+)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; VER="${VERSION:-4.2.0}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
bash "$ROOT/packaging/linux/stage.sh" "$T/pkg"
install -d "$T/pkg/DEBIAN" "$ROOT/dist"
SIZE=$(du -sk "$T/pkg" | cut -f1)
cat > "$T/pkg/DEBIAN/control" <<CTL
Package: fdms-invoiceguard
Version: $VER
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-tk, python3-pyodbc, python3-requests, python3-xlsxwriter, unixodbc
Recommends: msodbcsql18
Installed-Size: $SIZE
Maintainer: ZEROBUG INC <support@zerobug.invalid>
Description: FDMS InvoiceGuard - fiscal day invoice validator
 Pick a branch and the app reads its Fiscal Day Entry table, finds the most
 recent fiscal day that failed to close, and verifies every invoice of that
 day against ZIMRA FDMS, producing an Excel report.
 .
 Needs Microsoft ODBC Driver 18 for SQL Server; run
 /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh as root to install it.
CTL
echo "/etc/fdms-invoiceguard/settings.json.example" > /dev/null
cat > "$T/pkg/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q 2>/dev/null || true
if ! odbcinst -q -d 2>/dev/null | grep -qi "SQL Server"; then
  echo "FDMS InvoiceGuard: SQL Server ODBC driver not found. Run: sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh"
fi
exit 0
PI
chmod 0755 "$T/pkg/DEBIAN/postinst"
find "$T/pkg" -type d -exec chmod 0755 {} +
OUT="$ROOT/dist/fdms-invoiceguard_${VER}_all.deb"
if command -v dpkg-deb >/dev/null 2>&1; then
  dpkg-deb --root-owner-group --build "$T/pkg" "$OUT"
else
  # Build the .deb container directly (ar + tar) on non-Debian build hosts.
  printf '2.0\n' > "$T/debian-binary"
  ( cd "$T/pkg/DEBIAN" && tar --owner=0 --group=0 -czf "$T/control.tar.gz" ./control ./postinst )
  ( cd "$T/pkg" && tar --exclude=./DEBIAN --owner=0 --group=0 -czf "$T/data.tar.gz" . )
  rm -f "$OUT"
  ( cd "$T" && ar rc "$OUT" debian-binary control.tar.gz data.tar.gz )
fi
