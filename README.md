# FDMS InvoiceGuard v4.9
ZEROBUG INC

A desktop app for Windows, Debian/Ubuntu and Fedora/RHEL. You pick a **branch**. It connects, reads that branch's *Fiscal Day Entry* table, works out which fiscal day needs verifying, checks every invoice of that day with ZIMRA, and writes an Excel report. Every day is tagged with its **Reconciliation Mode** (auto / manual / auto-close failed).

## Download

Pre-built packages are published on the [Releases](../../releases/latest) page:

| Platform | Asset | Install |
|---|---|---|
| Windows 10/11 (64-bit) | `FDMS_InvoiceGuard_Setup_4.9.exe` | Run the installer |
| Debian / Ubuntu | `fdms-invoiceguard_4.9_all.deb` | `sudo apt install ./fdms-invoiceguard_4.9_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.9.noarch.rpm` | `sudo dnf install ./fdms-invoiceguard-4.9.noarch.rpm` |
| Source | `FDMS_InvoiceGuard_v4.9_source.zip` | Complete v4.9 source tree |

After installing on Linux, run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh` once to add the Microsoft ODBC Driver 18 for SQL Server.

## How the day is chosen (no more hunting)

Newest fiscal day first, one row per day (the latest entry for a day decides its status, so a day that failed and was later re-closed is *not* reported as failed):

* latest day **Open / Closing** → select the most recent earlier day whose close **failed**
* latest day **Closed** → select the most recent day whose close **failed** (searched through up to 2000 history rows, not just the last 5)
* latest day **Failed** → select that day
* nothing failed → says so; you can still click any of the recent day cards to scan it

Nothing starts automatically. The banner tells you *which* day was selected and the **SCAN DAY** button starts verification only when you press it. In Settings you can turn on *Start scanning automatically once the day is found* if you do want it to run straight away.

The recent days are shown as cards with status, **reconciliation mode**, open/close time and invoice count. Click a card to override the selection, or enter a fiscal day number beside the history and choose **Find day** to select an older day from the loaded history. The existing **SCAN DAY** button then scans that selected day.

## Reconciliation Mode (v4.1)
The *Fiscal Day Entry* table's `Reconciliation Mode` column is read for every day. The app understands
`Automatic`/`Auto`/`Manual` and values such as `Auto close failed` or `Failed to close automatically`.
If the column stores **numbers** (a NAV option field), map them once in Settings → reconciliation mapping
(e.g. `0=MANUAL`, `1=AUTO`). Each day card, the CSV export and the Excel report all show the mode;
a failed day whose mode is auto is highlighted as **Auto · failed**.

## Branch data
`app/branches.json` merges your three sources: 29 branches, IP, database, posted-documents table, fiscal-day-entry table. All 29 IPs agree between the old app and the spreadsheet. A few entries needed correcting and are kept as fallbacks, and the app also auto-discovers any `*$Fiscal Day Entry` table in the database if a name is wrong:

* Chipinge Hardware: the database is `CHPHW-2019`; the old `CHPHW` name is only a fallback. Chipinge Wholesale uses `CHWS-2024`, with `CHIPWS-2024` only as a fallback.
* Chipinge table names use the confirmed **CHIPINGE** spelling (e.g. `N RICHARDS CHIPINGE HW - 2019$Posted POS Document`). The old `CHINGE` spelling is kept as a `posted_table_alts` / fiscal / company fallback, so QR reads and the submission check still work if the database uses the older name. The branch names are **Chipinge Hardware** and **Chipinge Wholesale**.
* Zvishavane: the canonical tables use `N Richards Zvishavane - 2019` (company, posted POS and fiscal-day entries). The `TN Richards Zvishavane - 2019` spelling is kept as a `posted_table_alts` / fiscal / company fallback.

Branch overrides: put a `branches.json` in the app's config folder (`%APPDATA%\FDMS_InvoiceGuard` or `~/.config/fdms-invoiceguard`) and it wins over the bundled one.

### Customer lookup and invoice reports
The **Customers** lookup searches the selected branch's `$Customer` table as you type. It is read-only and shows the customer number, name, phone, email, currency, VAT registration number, taxpayer identification number, and LE KYC exemption status. Select a result and use **Full customer details**, or double-click it, to open a large details window. From a failed invoice, select **View customer card** to look up that invoice's client code.

Invoice customer properties are joined using Posted POS Document's `Sell-to_Buy-from No_` and Customer's `No_`. The separate `Client Code` is still included in the invoice report.

Both valid and invalid invoice sheets include the client code, system invoice number, customer details, currency code, and total amount (next to the currency code). KYC exemption and customer-match fields are omitted from the report. The report summary identifies the customer table and notes incomplete lookups.

### Legacy SQL servers (e.g. Jerera)
If a branch fails with `SSL provider: error:0a000102:ssl routines::unsupported protocol`, that server cannot speak TLS 1.2, which ODBC Driver 18 requires. The app now retries automatically with an older ODBC driver if one is installed. To fix it permanently, either enable TLS 1.2 on that SQL Server, install **ODBC Driver 17 for SQL Server**, or pin a driver for just that branch:

```json
"Jerera": { "db": "...", "ip": "...", "odbc_driver": "ODBC Driver 17 for SQL Server", "...": "..." }
```

The error message itself now explains these three options instead of showing a raw ODBC code.

### Database access errors (e.g. Chipinge Hardware)
Error `4060` / `Cannot open database "..." requested by the login` is **not** a wrong password — SQL Server refused the login on that database. The message now shows the exact database names the app tried and the server. If the name changed, it can be added as a `db_alts` fallback for that branch; if the name is correct, the DBA must grant the login access to that database.

## ZIMRA availability & branch offline flag

On startup the desktop app pings `fdms.zimra.co.zw` and shows a live indicator under the title. If the portal is down the strip turns **red**, names the host and shows **when it went down** (remembered across restarts). Scanning a fiscal day is then blocked with a clear error until the indicator says **ONLINE**. Use *Check now* to retry, or it retries automatically every minute.

Each branch also has a `$Company Information` table (`company_table` in `branches.json`; the Chipinge branches use the confirmed `CHIPINGE` spelling, with `CHINGE` kept as a fallback). Selecting a branch reads its `offline` column and shows *Branch: ONLINE/OFFLINE*. The **Set branch OFFLINE / Set branch ONLINE** button writes `1` / `0` to that column. That button needs `UPDATE` permission on this one column; everything else remains read-only. The company flag is a manual marker - only the live ZIMRA ping blocks invoice checking.

## Scan controls
* **SCAN DAY** verifies the selected day. The banner always shows what is happening.
* **Pause** suspends checking between receipts; the elapsed timer stops too. **Resume** carries on.
* **Stop** acts on the first click, cancels queued receipts, finishes the few checks already in flight and saves a partial report. No confirmation dialog to fight with.
* Switching branches while a scan is running is blocked with an inline message rather than a modal popup.

SQL authentication is requested on **every branch switch** (the v4.1 behaviour). The username and password are used for that connection only — they are never cached or written to `settings.json`.

### Submission check and report accuracy
Before reading QR codes, the app reads `[FDMS Exported to Zimra]` (also accepting the database spelling `[FDMS Eported to Zimra]`) from the branch's Posted POS Document table. **Every invoice that is not positively flagged as exported counts as not submitted** — even a single one blocks the scan with a *Not submitted to ZIMRA* dialog, in both the GUI and the CLI. If the flag column cannot be read, the app blocks the scan and explains that submission status could not be verified. The Excel report's SUMMARY records **ZIMRA submission**, **Exported to ZIMRA**, **Not exported** and the **Posted POS table** used.

Receipt classification is strict: `NOT FOUND`, `NOT VALID`, validation errors and invalid receipts are failures before any positive match is considered; `INVOICE IS VALID` is the only unambiguous pass. Ambiguous or "valid-looking" error pages can never be counted as valid.

## Fiscal Day Status values
The status text is recognised by meaning: anything containing *fail* = failed close, *initiat/closing/pending* = closing, *clos* = closed, *open* = open (this covers `FiscalDayCloseFailed`, `Close Day Failed`, etc.). If the column holds **numbers** (a NAV option field) the app asks you once what each number means and remembers it (Settings → status mapping). Columns are found by name (`Fiscal Day No_`, `Fiscal Day Status`, `Entry No_`, `...Open/Close Date/Time`). If your column names differ, set overrides under `columns` in settings.

## Safe on live branches
Read-only SELECTs, `READ UNCOMMITTED` + `NOLOCK`, 5-second lock timeout, 30-second query timeout (the only write is the optional Company Information `offline` toggle). Use a **read-only SQL login**. Counts filter on `[FDMS Fiscal Day No_]`; if that column has no index on the larger branches, the first probe may be slower there.

## Responsive window
The layout reflows instead of clipping: the branch rail collapses on narrow windows, the day cards go from 5 columns to 3 then 2, fonts scale with the window, and the app can be resized down to 740×520. **F11** toggles full screen, **Esc** leaves it, and the sidebar has its own show/hide button. The activity log is capped so long scans stay fast, and repaints are throttled while the window is minimised.

## Install
### Windows
On a Windows PC with Python 3.10+ (64-bit): double-click `packaging\windows\build_windows.bat`. It produces `dist\FDMS_InvoiceGuard\FDMS_InvoiceGuard.exe` and, if Inno Setup 6 is installed, `dist\FDMS_InvoiceGuard_Setup_4.9.exe`. The package excludes pandas; Windows' built-in "SQL Server" ODBC driver is enough.

### Debian / Ubuntu
```
sudo apt install ./fdms-invoiceguard_4.9_all.deb
sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh   # Microsoft ODBC Driver 18 (needed on Linux)
fdms-invoiceguard                                              # or the menu entry
```
### Fedora / RHEL / Rocky / Alma
```
sudo dnf install ./fdms-invoiceguard-4.9.noarch.rpm
sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh
```
(RHEL-family needs EPEL for `python3-pyodbc`.) The SQL login is requested when you pick a branch and again on every branch switch; it is never saved to disk.

Headless / scripting: `fdms-invoiceguard-cli list | probe "Karoi" | scan "Karoi" [--day N]`.

## Tested here / not tested here
* Tested: detection logic, numeric and alternate table names, password/IP scrubbing, read-only SQL, the GUI unit surface, `.deb` install and installed layout, `.rpm` metadata.
* **Not tested: a real SQL Server and real ZIMRA calls**, and the **Windows build** (it must be built on Windows; `build_windows.bat` / the GitHub workflow do it). The `.rpm` was built but not installed on a Fedora machine. `install-odbc-driver.sh` follows Microsoft's published steps but was not run (no network to Microsoft here).

## Repository layout

```
app/                    Shared engine, GUI, CLI and branches.json
packaging/linux/        .deb / .rpm staging and build scripts
packaging/windows/      PyInstaller spec, Inno Setup script, build.bat
tests/                  Core unit tests
tools/build_branches.py Regenerates app/branches.json from the branch sources
.github/workflows/      CI: tests, Windows installer + Linux packages, GitHub Release on tags
```

## Releasing

CI tests, builds installers and publishes a GitHub Release whenever a `v*` tag is pushed. See [RELEASING.md](RELEASING.md) for the full step-by-step.
