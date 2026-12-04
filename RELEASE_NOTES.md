# FDMS InvoiceGuard v4.5

v4.5 rebuilds the desktop release from the active modular application and aligns the legacy root PyInstaller entry point with the same application used by the Windows and Linux package builds. The dashboard remains deferred; this is a desktop-only release.

The v4.3 workflow and interface are retained: choose a branch, let the app inspect Fiscal Day Entry and select the most recent failed close, then start verification when ready. The current 29-branch configuration was compared with the supplied v3.4 configuration; all branch names, database names, IPs, and configured fiscal/posted table names match. v4.3's corrected table fallbacks remain active.

## Retained capabilities

- Automatic fiscal-day selection: when the latest day is open/closing, find the latest prior failed close; when it is closed, search history for the latest failed close.
- SQL credentials are requested on branch switches and are not saved.
- Submission checks block scans when invoices are not positively marked as exported; unreadable flags are reported as unverified.
- Strict ZIMRA result classification, pause/stop support with partial reports, and Excel audit summaries.
- Responsive desktop UI, live ZIMRA availability, branch offline status, and fallback handling for renamed tables/databases and older SQL TLS.
- Windows, Debian/Ubuntu, and Fedora/RHEL package builds.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.5.exe` |
| Debian / Ubuntu | `fdms-invoiceguard_4.5_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.5.noarch.rpm` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.5_source.zip` |
| Checksums | `SHA256SUMS` |

## Install

- **Windows:** run the installer. It upgrades earlier 4.x installations in place.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.5_all.deb`, then run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.5.noarch.rpm`, then run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.

Requires Python 3.10+ on Windows; Linux packages install their Python dependencies. A SQL login and Microsoft ODBC Driver 18 for SQL Server are required. The Windows build is produced by GitHub Actions.

## Verification

- Automated tests cover the fiscal-day decision, SQL mapping, report generation, and related core behavior.
- Real SQL Server and live ZIMRA endpoints are not exercised in CI.
