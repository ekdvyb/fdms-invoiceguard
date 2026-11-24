# FDMS InvoiceGuard v4.3

**Corrected republish:** the first v4.3 build used the wrong table prefixes for Zvishavane and both Chipinge branches. This replacement keeps the version number 4.3 and ships the verified table names below. The previous release and its tag were removed.

Rebuilt from the v4.2.0 codebase that was working, with the outstanding fixes applied and the branch table names corrected from your latest information.

## What changed

### Configuration (verified table names)
- **Zvishavane** — company table `N Richards Zvishavane - 2019$Company Information` and posted POS table `N Richards Zvishavane - 2019$Posted POS Document`. Fiscal-day entries use the same `N Richards Zvishavane - 2019` prefix. Database `ZVISH-2019`; the old `TN Richards ...` spelling is kept as a `posted_table_alts` / fiscal / company fallback.
- **Chipinge Hardware** — database `CHPHW-2019`, and all tables use the confirmed **CHIPINGE** spelling: `N RICHARDS CHIPINGE HW - 2019$Posted POS Document`, `N RICHARDS CHIPINGE HW - 2019$Fiscal Day Entry` and `N RICHARDS CHIPINGE HW - 2019$Company Information`. The old `CHPHW` database and `CHINGE` table spellings are kept as fallbacks (including `posted_table_alts`).
- **Chipinge Wholesale** — database `CHWS-2024`, with the confirmed `N RICHARDS CHIPINGE WS - 2024` prefix for all three tables; `CHINGE` is kept as a fallback, including for the posted POS table.

### SQL authentication
- **SQL authentication is requested on every branch switch**, as in v4.1. No SQL username or password is saved to disk, and there is no session-only cache and no "Forget login" setting.

### Submission check and accurate reporting (restored)
- The **Not submitted to ZIMRA** check is back and can no longer be skipped silently. It reads `[FDMS Exported to Zimra]` from the configured Posted POS table, trying the historical names in `posted_table_alts` when needed.
- **Strict check:** one unsubmitted invoice is enough to block the scan. Any value other than a positive export flag (`1`, `YES`, `TRUE`, `Y`) counts as not submitted — no more "majority exported" pass.
- If the flag column cannot be read, the app reports **UNVERIFIED - submission flag unreadable** instead of pretending the day was submitted, and verifies every receipt. The GUI and CLI both enforce this.
- Receipt classification is strict: negative evidence (`NOT FOUND`, `NOT VALID`, validation errors, invalid receipts) wins over any "VALID" text, so ambiguous pages are reported INVALID, not passed.
- Excel SUMMARY now records **ZIMRA submission**, **Exported to ZIMRA**, **Not exported** and the **Posted POS table** used, for accurate audit trails.

### Fixes carried forward
- **Legacy SQL servers (Jerera `unsupported protocol`)** — the app retries with an older installed ODBC driver when a server cannot speak TLS 1.2, and accepts a per-branch `odbc_driver` override.
- **Database access errors (4060)** now show every database name tried and explain that the name may have changed or the login needs access granted by the DBA.
- **Stop and Pause act immediately** — queued receipts are cancelled, stop is checked between ZIMRA requests, and a partial report is saved on stop.
- **Fiscal-day messaging** no longer claims a scan is running when the day was only selected for verification.
- **Branch switching** uses one SQL connection for the probe and the company-status read, with stale results discarded.
- **Responsive desktop UI** with a collapsible branch rail, reflowing day cards, scalable fonts and F11 full screen.
- **CI** installs `openpyxl` so the Excel report verification test passes from a clean checkout.

### Removed
- The XAMPP Fleet Dashboard and its collector remain removed. This is a desktop-only release.

### Packaging
- The RPM download is named `fdms-invoiceguard-4.3.noarch.rpm`. The RPM's internal release number is still required by the RPM format, so `rpm -q` shows `4.3-1`, but the filename no longer carries the confusing `-1`.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.3.exe` |
| Debian / Ubuntu | `fdms-invoiceguard_4.3_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.3.noarch.rpm` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.3_source.zip` |
| Checksums | `SHA256SUMS` |

## Install

- **Windows:** run the installer. It upgrades earlier 4.x installations in place.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.3_all.deb`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.3.noarch.rpm`, then `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.

Requires Python 3.10+ on Windows; Linux packages pull their own dependencies. A SQL login (read-only, plus UPDATE on Company Information for the toggle) and Microsoft ODBC Driver 18 for SQL Server are required.

## Verification

- Unit tests pass (`python3 tests/test_core.py`).
- Real SQL Server and live ZIMRA endpoints are not exercised in CI.

## Known limitations

- ZIMRA outage detection is based on the public portal answering HTTP requests; a partial outage affecting only some receipts may not be detected.
- Stopping a scan still waits for the handful of HTTP requests already in flight (bounded by the request timeout) before saving the partial report.
- The Windows installer is produced by GitHub Actions and must be downloaded from the release; it cannot be built on Linux.
- `install-odbc-driver.sh` follows Microsoft's published steps but was not run in this development environment.
