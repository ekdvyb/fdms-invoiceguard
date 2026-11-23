# FDMS InvoiceGuard v4 + Fleet Dashboard
ZEROBUG INC

Two parts that share one engine (`app/fdms_core.py`):

| Part | What it does |
|---|---|
| **InvoiceGuard** (Windows / Debian-Ubuntu / Fedora-RHEL) | You pick a **branch**. It connects, reads that branch's *Fiscal Day Entry* table, works out which fiscal day needs checking, verifies every invoice of that day with ZIMRA, and writes the Excel report. Every day is tagged with its **Reconciliation Mode** (auto / manual / auto-close failed). |
| **Fleet Dashboard** (XAMPP) | One page showing every branch: current fiscal day and status, invoices per day, 7-day trend, failed closes, full fiscal-day history. Data is stored in MySQL and is refreshed **only when you press Pull**. |

## Download

Pre-built packages are published on the [Releases](../../releases/latest) page:

| Platform | Asset | Install |
|---|---|---|
| Windows 10/11 (64-bit) | `FDMS_InvoiceGuard_Setup_4.1.0.exe` | Run the installer |
| Debian / Ubuntu | `fdms-invoiceguard_4.1.0_all.deb` | `sudo apt install ./fdms-invoiceguard_4.1.0_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.1.0-*.noarch.rpm` | `sudo dnf install ./fdms-invoiceguard-4.1.0-*.noarch.rpm` |
| XAMPP dashboard | `FDMS_Dashboard_xampp_4.1.0.zip` | Extract into `C:\xampp\htdocs\fdms` |
| Source | `FDMS_InvoiceGuard_v4.1.0_source.zip` | Complete v4.1.0 source tree |

After installing on Linux, run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh` once to add the Microsoft ODBC Driver 18 for SQL Server.

## How the day is chosen (no more hunting)
Newest fiscal day first, one row per day (the latest entry for a day decides its status, so a day that failed and was later re-closed is *not* reported as failed):

* latest day **Open / Closing** → scan the most recent earlier day whose close **failed**
* latest day **Closed** → scan the most recent day whose close **failed** (searched through up to 2000 history rows, not just the last 5)
* latest day **Failed** → scan that day
* nothing failed → says so; you can still click any of the 5 recent day cards to scan it

The last 5 days are shown as cards with status, **reconciliation mode**, open/close time and invoice count. Click a card to override.

## Reconciliation Mode (v4.1)
The *Fiscal Day Entry* table's `Reconciliation Mode` column is read for every day. The app understands
`Automatic`/`Auto`/`Manual` and values such as `Auto close failed` or `Failed to close automatically`.
If the column stores **numbers** (a NAV option field), map them once in Settings → reconciliation mapping
(e.g. `0=MANUAL`, `1=AUTO`); on the dashboard use `"recon_map": {"0": "MANUAL", "1": "AUTO"}` in `config.php`.
Each day card, the dashboard row, the history drawer, the CSV export and the Excel report all show the mode;
a failed day whose mode is auto is highlighted as **Auto · failed**.

## Branch data
`app/branches.json` merges your three sources: 29 branches, IP, database, posted-documents table, fiscal-day-entry table. All 29 IPs agree between the old app and the spreadsheet.
Two entries differed between sources and are kept as fallbacks, and the app also auto-discovers any `*$Fiscal Day Entry` table in the database if a name is wrong:

* Chipinge Hardware / Chipinge Wholesale: your fiscal-entry file spells them "CHINGE"; the old app says "CHIPINGE". Wholesale database: old app `CHIPWS-2024`, fiscal file `CHWS-2024` (both tried).

Branch overrides: put a `branches.json` in the app's config folder (`%APPDATA%\FDMS_InvoiceGuard` or `~/.config/fdms-invoiceguard`) and it wins over the bundled one.

## ZIMRA availability & branch offline flag

On startup the desktop app pings `fdms.zimra.co.zw` and shows a live indicator under the title. If the portal is down the strip turns **red**, names the host and shows **when it went down** (remembered across restarts). Scanning a fiscal day is then blocked with a clear error until the indicator says **ONLINE**. Use *Check now* to retry, or it retries automatically every minute.

Each branch also has a `$Company Information` table (`company_table` in `branches.json`; the Chipinge branches keep the `CHINGE` spelling from your config with the `CHIPINGE` name as fallback). Selecting a branch reads its `offline` column and shows *Branch: ONLINE/OFFLINE*. The **Set branch OFFLINE / Set branch ONLINE** button writes `1` / `0` to that column. That button needs `UPDATE` permission on this one column; everything else remains read-only. The company flag is a manual marker - only the live ZIMRA ping blocks invoice checking.

## Fiscal Day Status values
The status text is recognised by meaning: anything containing *fail* = failed close, *initiat/closing/pending* = closing, *clos* = closed, *open* = open (this covers `FiscalDayCloseFailed`, `Close Day Failed`, etc.). If the column holds **numbers** (a NAV option field) the app asks you once what each number means and remembers it (Settings → status mapping, or `status_map` in the dashboard `config.php`).
Columns are found by name (`Fiscal Day No_`, `Fiscal Day Status`, `Entry No_`, `...Open/Close Date/Time`). If your column names differ, set overrides under `columns` in settings.

## Safe on live branches
Read-only SELECTs, `READ UNCOMMITTED` + `NOLOCK`, 5-second lock timeout, 30-second query timeout (the only write is the optional Company Information `offline` toggle). The dashboard collector reads **4 branches at a time** (configurable) and does one grouped count query per branch. Use a **read-only SQL login**. Counts filter on `[FDMS Fiscal Day No_]`; if that column has no index on the larger branches, the first pull may be slower there.

## Install
### Windows
On a Windows PC with Python 3.10+ (64-bit): double-click `packaging\windows\build_windows.bat`. It produces `dist\FDMS_InvoiceGuard\FDMS_InvoiceGuard.exe` and, if Inno Setup 6 is installed, `dist\FDMS_InvoiceGuard_Setup_4.1.0.exe`. No pandas any more, so the build is much smaller. Windows' built-in "SQL Server" ODBC driver is enough.

### Debian / Ubuntu
```
sudo apt install ./fdms-invoiceguard_4.1.0_all.deb
sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh   # Microsoft ODBC Driver 18 (needed on Linux)
fdms-invoiceguard                                              # or the menu entry
```
### Fedora / RHEL / Rocky / Alma
```
sudo dnf install ./fdms-invoiceguard-4.1.0-1*.noarch.rpm
sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh
```
(RHEL-family needs EPEL for `python3-pyodbc`.) First start asks for the SQL login once; after that you only pick a branch. For rollout, put `sql_user`/`sql_password` in `/etc/fdms-invoiceguard/settings.json` (see the `.example`) or `C:\ProgramData\FDMS_InvoiceGuard\settings.json`.

Headless / scripting: `fdms-invoiceguard-cli list | probe "Karoi" | scan "Karoi" [--day N]`.

### Dashboard on XAMPP
1. Copy the `dashboard` folder to `C:\xampp\htdocs\fdms` and start **Apache** and **MySQL**.
2. Install Python 3.10+ and run `pip install -r collector\requirements.txt`.
3. Open `http://localhost/fdms/setup.php` – it creates `config.php`. Edit it: SQL login (read-only), MySQL password if any, `dashboard.python` (full path to `python.exe` if `python` isn't on PATH), optional dashboard `password`. Reload setup until every line is green, then click *Lock setup*.
4. Open `http://localhost/fdms/` and press **Pull all branches**. Row click = history drawer; per-row *Pull* refreshes a single branch; filters, search, CSV export.

`config.php` holds passwords but is a PHP file with a guard line, so Apache can never serve it as text. For scheduled off-hours pulls, point Task Scheduler/cron at `collector/run_pull.bat` / `.sh`.

## Tested here / not tested here
* Tested: detection logic (12 unit tests incl. open day, deep history, fail-then-fixed, numeric statuses, alternate table names, password/IP scrubbing, read-only SQL), the collector against MariaDB with 29 simulated branches (one unreachable), dashboard login/CSRF, the Pull button end to end, GUI rendering, `.deb` install and the installed layout, `.rpm` metadata.
* **Not tested: a real SQL Server and real ZIMRA calls**, and the **Windows build** (it must be built on Windows; `build_windows.bat` / the GitHub workflow do it). The `.rpm` was built but not installed on a Fedora machine. `install-odbc-driver.sh` follows Microsoft's published steps but was not run (no network to Microsoft here).

## Repository layout

```
app/                    Shared engine, GUI, CLI and branches.json
dashboard/              XAMPP dashboard (PHP) + Python collector
packaging/linux/        .deb / .rpm staging and build scripts
packaging/windows/      PyInstaller spec, Inno Setup script, build.bat
tests/                  Core unit tests and collector end-to-end test
tools/build_branches.py Regenerates app/branches.json from the branch sources
.github/workflows/      CI: builds Windows installer + Linux packages on tags
```

## Development

```bash
# Core logic tests (no SQL Server needed)
python3 tests/test_core.py

# Run the GUI
python3 app/fdms_guard.py

# Run the CLI
python3 app/fdms_cli.py list
```

Runtime dependencies: `requests`, `pyodbc`, `xlsxwriter` (`pip install -r requirements.txt`). Tkinter ships with Python. `pandas` is not required.

Build packages locally:

```bash
bash packaging/linux/build_deb.sh     # -> dist/*.deb
bash packaging/linux/build_rpm.sh     # -> dist/*.rpm   (needs rpmbuild)
packaging\windows\build_windows.bat   # -> dist\FDMS_InvoiceGuard\ + installer (Windows)
```

## Releasing

CI builds installers whenever a `v*` tag is pushed. See [RELEASING.md](RELEASING.md) for the full step-by-step.
