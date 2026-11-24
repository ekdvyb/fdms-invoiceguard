# FDMS InvoiceGuard v4.2.1

A polish-and-correctness release of the desktop app (Windows, Debian/Ubuntu, Fedora/RHEL).

## What changed

### Fixed
- **Zvishavane company table** — the `Company Information` entry is correct and syntactically complete again. The app also tries the `N Richards Zvishavane - 2019$Company Information` spelling as a fallback if the configured `TN Richards Zvishavane - 2019$Company Information` table is not present, so either database variant works without editing config files.
- **Stop now works on the first click.** The confirmation dialog is gone. Stop cancels every queued receipt, checks the stop flag between ZIMRA requests, finishes only the few checks already in flight, and saves a partial report. The banner and status chip switch to *Stopping…* immediately so you can see it responded.
- **Pause actually suspends verification** between requests instead of only at the start of a receipt. The elapsed timer freezes while paused, and the banner reports how many receipts were checked before the pause.
- **No more misleading "scanning it" message.** When the app detects that the latest fiscal day failed to close, it now says the day is *selected for verification* and asks you to press **SCAN** — it does not claim a scan is running when nothing was started.
- **Legacy SQL servers (Jerera `unsupported protocol`)** — a branch whose SQL Server cannot negotiate TLS 1.2 now retries automatically with an older installed ODBC driver. You can also pin a driver per branch with `"odbc_driver"` in `branches.json`. The raw ODBC SSL failure is replaced with a message explaining the three fixes.
- **Branch switching** uses one SQL connection for both the fiscal-day probe and the offline-state read, replaces modal "scan running" interruptions with inline feedback, and ignores arrow-key navigation so scrolling the branch list never opens a login dialog or connects by accident.

### Visuals & feel
- Desktop layout is genuinely fluid: the branch rail collapses on narrow windows, the day cards reflow to 3 or 2 columns, fonts scale with the window, and the window can be resized down to 740×520 without clipping.
- **F11** toggles full screen, **Esc** leaves it, and the sidebar has its own show/hide button. Stronger contrast, a cleaner accent rail and clear status transitions make the whole app easier to read at a glance.

### Performance
- UI updates are throttled while the window is minimised, the activity log is capped at 1,200 lines, and repeated connection setup during a branch switch was removed.
- The SQL login is held in memory for the session only (never written to `settings.json`) so moving between branches is instant. Turn it off, or use **Forget login now**, in Settings.

### Everything from v4.2.0
- ZIMRA availability indicator with remembered down-time and blocked scanning.
- Per-branch Company Information offline flag.
- 29 pre-configured branches, branch-only invoice validation, automatic failed fiscal-day detection, Reconciliation Mode and Excel reports.

### Removed
- The XAMPP Fleet Dashboard and its Python collector have been removed from the project. This release is the desktop app only.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.2.1.exe` |
| Debian / Ubuntu | `fdms-invoiceguard_4.2.1_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.2.1-1.noarch.rpm` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.2.1_source.zip` |
| Checksums | `SHA256SUMS` |

## Install

- **Windows:** run the installer.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.2.1_all.deb`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.2.1-1*.noarch.rpm`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.

Requires Python 3.10+ on Windows; Linux packages pull their own dependencies. A SQL login (read-only, plus UPDATE on Company Information for the toggle) and Microsoft ODBC Driver 18 for SQL Server are required.

## Verification

- Unit tests pass (`python3 tests/test_core.py`).
- Real SQL Server and live ZIMRA endpoints are not exercised in CI.

## Known limitations

- ZIMRA outage detection is based on the public portal answering HTTP requests; a partial outage affecting only some receipts may not be detected.
- Stopping a scan still waits for the handful of HTTP requests already in flight (bounded by the request timeout) before saving the partial report.
- The Windows installer is produced by GitHub Actions and must be downloaded from the release; it cannot be built on Linux.
- `install-odbc-driver.sh` follows Microsoft's published steps but was not run in this development environment.
