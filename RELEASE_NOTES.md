# FDMS InvoiceGuard v4.2.2

A small patch release of the desktop app (Windows, Debian/Ubuntu, Fedora/RHEL) correcting the Chipinge Hardware database name.

## What changed

### Fixed
- **Chipinge Hardware database** — the live database is `CHPHW-2019`, not the `CHPHW` name carried over from the old v3.3 config. Selecting Chipinge Hardware no longer fails with `Cannot open database ... (4060)` / "Could not read/update Chipinge Hardware". The old name is kept as a fallback for installs that still use it, and the source `BRANCH_CONFIGs on company information table.txt` has been corrected to match.
- **Database access errors are now explained** — SQL error 4060 no longer shows only a raw ODBC code. The message lists every database name the app tried and the server, and explains that either the name changed (send it to us to add a fallback) or the login needs access granted by the DBA. This is not a wrong-password error.
- **Test dependency** — CI now installs `openpyxl`, which the Excel report verification test needs. All five build jobs pass from a clean checkout.

### Everything from v4.2.1
- Zvishavane company table fixed, with both `TN Richards` and `N Richards` spellings accepted.
- Stop and Pause act immediately; queued receipts are cancelled and a partial report is saved on stop.
- The fiscal-day banner no longer claims a scan is running when the day was only selected for verification.
- Legacy SQL servers that cannot negotiate TLS 1.2 (e.g. Jerera) automatically retry with an older installed ODBC driver; a per-branch `odbc_driver` override is also supported.
- Fluid responsive UI: reflowing cards, collapsible sidebar, scalable fonts, F11 full screen, smoother branch switching with a session-only login.
- ZIMRA availability indicator, per-branch Company Information offline flag, 29 pre-configured branches and Excel reports.
- The XAMPP Fleet Dashboard and its collector were removed — this is a desktop-only release.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.2.2.exe` |
| Debian / Ubuntu | `fdms-invoiceguard_4.2.2_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.2.2-1.noarch.rpm` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.2.2_source.zip` |
| Checksums | `SHA256SUMS` |

## Install

- **Windows:** run the installer. It upgrades v4.2.1 in place.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.2.2_all.deb`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.2.2-1*.noarch.rpm`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.

Requires Python 3.10+ on Windows; Linux packages pull their own dependencies. A SQL login (read-only, plus UPDATE on Company Information for the toggle) and Microsoft ODBC Driver 18 for SQL Server are required.

## Verification

- Unit tests pass (`python3 tests/test_core.py`, 23 tests).
- Real SQL Server and live ZIMRA endpoints are not exercised in CI.

## Known limitations

- ZIMRA outage detection is based on the public portal answering HTTP requests; a partial outage affecting only some receipts may not be detected.
- Stopping a scan still waits for the handful of HTTP requests already in flight (bounded by the request timeout) before saving the partial report.
- The Windows installer is produced by GitHub Actions and must be downloaded from the release; it cannot be built on Linux.
- `install-odbc-driver.sh` follows Microsoft's published steps but was not run in this development environment.
