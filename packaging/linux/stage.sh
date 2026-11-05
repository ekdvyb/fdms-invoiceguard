#!/bin/bash
# Usage: stage.sh <dest-root>   - lays out the installed filesystem tree shared by the .deb and .rpm
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
D="${1:?dest}"
rm -rf "$D"
install -d "$D/usr/lib/fdms-invoiceguard" "$D/usr/bin" "$D/usr/share/fdms-invoiceguard" \
           "$D/usr/share/applications" "$D/usr/share/icons/hicolor/256x256/apps" "$D/usr/share/doc/fdms-invoiceguard" "$D/etc/fdms-invoiceguard"
install -m 0644 "$ROOT"/app/fdms_core.py "$ROOT"/app/fdms_guard.py "$ROOT"/app/fdms_cli.py "$ROOT"/app/branches.json "$D/usr/lib/fdms-invoiceguard/"
install -m 0644 "$ROOT"/app/assets/fdms.png "$ROOT"/app/assets/fdms.ico "$D/usr/share/fdms-invoiceguard/"
install -m 0644 "$ROOT"/app/assets/fdms.png "$D/usr/share/icons/hicolor/256x256/apps/fdms-invoiceguard.png"
install -m 0644 "$ROOT"/packaging/linux/fdms-invoiceguard.desktop "$D/usr/share/applications/"
install -m 0755 "$ROOT"/packaging/linux/install-odbc-driver.sh "$D/usr/share/doc/fdms-invoiceguard/"
install -m 0644 "$ROOT"/README.md "$D/usr/share/doc/fdms-invoiceguard/README.md"
install -m 0644 "$ROOT"/packaging/linux/settings.json.example "$D/etc/fdms-invoiceguard/settings.json.example"
printf '#!/bin/sh\nexec python3 /usr/lib/fdms-invoiceguard/fdms_guard.py "$@"\n' > "$D/usr/bin/fdms-invoiceguard"
printf '#!/bin/sh\nexec python3 /usr/lib/fdms-invoiceguard/fdms_cli.py "$@"\n' > "$D/usr/bin/fdms-invoiceguard-cli"
chmod 0755 "$D/usr/bin/fdms-invoiceguard" "$D/usr/bin/fdms-invoiceguard-cli"
