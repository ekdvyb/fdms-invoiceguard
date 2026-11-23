# FDMS InvoiceGuard v4.2.0

Feature release on top of the unified **InvoiceGuard v4 + Fleet Dashboard**.

## Highlights

- **ZIMRA availability indicator** — the app pings `fdms.zimra.co.zw` on startup
  and every minute. When the portal is down the strip turns red, shows when it
  went down (remembered across restarts), and scanning a fiscal day is blocked
  with a clear message until it says ONLINE.
- **Per-branch Company Information offline flag** — each branch config now has
  its `$Company Information` table name. Selecting a branch shows its offline
  state; the **Set branch OFFLINE / Set branch ONLINE** button writes `1` / `0`
  to the `offline` column. This is a manual marker and needs UPDATE permission
  on that one column; scanning itself stays read-only.
- **29 branches pre-configured**, including the `CHINGE`/`CHIPINGE` name
  variants for the Chipinge Company Information tables.
- Everything from v4.1: branch-only workflow, automatic failed fiscal-day
  detection, Reconciliation Mode, the XAMPP fleet dashboard, and Excel reports.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.2.0.exe` (built by CI) |
| Debian / Ubuntu | `fdms-invoiceguard_4.2.0_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.2.0-1.noarch.rpm` |
| XAMPP dashboard | `FDMS_Dashboard_xampp_4.2.0.zip` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.2.0_source.zip` |

## Install

- **Windows:** run the installer.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.2.0_all.deb`,
  then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.2.0-1*.noarch.rpm`,
  then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Dashboard:** extract into `C:\xampp\htdocs\fdms`, then open
  `http://localhost/fdms/setup.php`.

Requires Python 3.10+ on Windows; Linux packages pull their own dependencies.
A SQL login (read-only, plus UPDATE on Company Information for the toggle) and
Microsoft ODBC Driver 18 for SQL Server are required.

## Known limitations

- Real SQL Server and real ZIMRA calls were not exercised here; the logic is
  covered by 18 unit tests plus a 29-branch simulated collector test.
- ZIMRA outage detection is based on the public portal answering HTTP requests;
  a partial outage affecting only some receipts may not be detected.
- The Windows installer is produced by the GitHub Actions workflow and must be
  downloaded from the workflow run or the release; it cannot be built on Linux.
- `install-odbc-driver.sh` follows Microsoft's published steps but was not run
  in this environment.
