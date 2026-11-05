# FDMS InvoiceGuard v4.1.0

First tagged release of the unified **InvoiceGuard v4 + Fleet Dashboard**.

## Highlights

- **Branch-only workflow** — pick a branch; the app reads its *Fiscal Day Entry*
  table and works out which day needs checking. No hunting for failed days.
- **Reconciliation Mode** for every fiscal day (Auto / Manual / Auto-close
  failed) in the day cards, dashboard, history drawer, CSV export and Excel report.
- **Fleet Dashboard** for XAMPP: current fiscal day, invoices per day, 7-day
  trend, failed closes and full history for all 29 branches. Data is pulled from
  MySQL only when you press **Pull**.
- **29 branches pre-configured** (`app/branches.json`), with automatic table
  discovery if a table name changes.
- **Read-only and safe** — `SELECT` only, `READ UNCOMMITTED` / `NOLOCK`,
  5-second lock timeout, 30-second query timeout, 4 parallel branches.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.1.0.exe` (built by CI) |
| Debian / Ubuntu | `fdms-invoiceguard_4.1.0_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.1.0-3.noarch.rpm` |
| XAMPP dashboard | `FDMS_Dashboard_xampp_4.1.0.zip` |
| Windows source snapshot | `FDMS_InvoiceGuard_v4.1.0_windows_source.zip` |

## Install

- **Windows:** run the installer.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.1.0_all.deb`,
  then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.1.0-3*.noarch.rpm`,
  then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Dashboard:** extract into `C:\xampp\htdocs\fdms`, then open
  `http://localhost/fdms/setup.php`.

Requires Python 3.10+ on Windows; Linux packages pull their own dependencies.
A read-only SQL login and Microsoft ODBC Driver 18 for SQL Server are required.

## Known limitations

- Real SQL Server and real ZIMRA calls were not exercised in this build; the
  logic is covered by 15 unit tests plus a 29-branch simulated collector test.
- The Windows installer is produced by the GitHub Actions workflow and must be
  downloaded from the workflow run or this release; it cannot be built on Linux.
- `install-odbc-driver.sh` follows Microsoft's published steps but was not run
  in this environment.
