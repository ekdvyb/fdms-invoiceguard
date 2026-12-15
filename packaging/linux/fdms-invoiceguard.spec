Name:           fdms-invoiceguard
Version:        %{?ver}%{!?ver:4.9}
Release:        1%{?dist}
Summary:        FDMS InvoiceGuard - fiscal day invoice validator
License:        Proprietary
URL:            https://zerobug.invalid
BuildArch:      noarch
Source0:        fdms-invoiceguard-root.tar.gz
Requires:       python3 >= 3.9
Requires:       python3-tkinter
Requires:       python3-pyodbc
Requires:       python3-requests
# Fedora/RHEL ship this as python3-xlsxwriter (case-sensitive). The old
# python3-XlsxWriter spelling matched no package and broke `dnf install`.
Requires:       python3-xlsxwriter
Requires:       unixODBC
Recommends:     msodbcsql18
AutoReqProv:    no

%description
Pick a branch and the app reads its Fiscal Day Entry table, finds the most recent
fiscal day that failed to close, and verifies every invoice of that day against
ZIMRA FDMS, producing an Excel report.
Needs Microsoft ODBC Driver 18 for SQL Server: run
/usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh as root.

%prep

%build

%install
mkdir -p %{buildroot}
tar -xzf %{SOURCE0} -C %{buildroot}

%post
if ! odbcinst -q -d 2>/dev/null | grep -qi "SQL Server"; then
  echo "FDMS InvoiceGuard: SQL Server ODBC driver not found. Run: sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh"
fi
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || :
update-desktop-database -q 2>/dev/null || :

%posttrans
# unixODBC on Fedora 42+ generates /etc/odbcinst.ini from drop-in snippets and
# drops entries that packages write the old way, so msodbcsql18 can be installed
# yet invisible to pyodbc. Re-register it as a drop-in if it is missing.
if ! odbcinst -q -d 2>/dev/null | grep -qi "SQL Server"; then
  drv="$(ls /opt/microsoft/msodbcsql18/lib64/libmsodbcsql-18.*.so.* 2>/dev/null | head -n1)"
  if [ -n "$drv" ] && [ -d /usr/lib/odbc/odbcinst.d ] && command -v odbcinst-generate >/dev/null 2>&1; then
    mkdir -p /etc/odbc/odbcinst.d
    printf '[ODBC Driver 18 for SQL Server]\nDescription=Microsoft ODBC Driver 18 for SQL Server\nDriver=%s\nUsageCount=1\n' "$drv" \
      > /etc/odbc/odbcinst.d/20-msodbcsql18.ini
    odbcinst-generate || :
  fi
fi

%files
%dir /etc/fdms-invoiceguard
%config(noreplace) /etc/fdms-invoiceguard/settings.json.example
/usr/bin/fdms-invoiceguard
/usr/bin/fdms-invoiceguard-cli
/usr/lib/fdms-invoiceguard
/usr/share/fdms-invoiceguard
/usr/share/applications/fdms-invoiceguard.desktop
/usr/share/icons/hicolor/256x256/apps/fdms-invoiceguard.png
/usr/share/doc/fdms-invoiceguard

%changelog
* Tue Dec 15 2026 ZEROBUG INC <support@zerobug.invalid> - 4.9-1
- Add fiscal-day number search to history and allow scanning the selected day.

* Fri Dec 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.8-1
- Match invoice customers using Posted POS Document's Sell-to_Buy-from No_
  against Customer No_, preserving Client Code in reports.

* Fri Dec 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.7-1
- Add a large customer details dialog to the customer lookup, accessible from
  selected search results and by double-clicking a result.

* Fri Dec 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.6-1
- Recognize the branch export flag spelling "FDMS EPORTED TO ZIMRA" and block
  scans unless every invoice is confirmed exported.
- Add read-only customer lookup and include client/customer details in reports.

* Fri Dec 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.5-1
- Rebuilt release from the active modular desktop app and aligned the root
  PyInstaller spec with the Windows/Linux v4.5 package target.
- Retained the v4.3 fiscal-day selection, branch fallbacks, submission checks,
  responsive UI, and verified 29-branch configuration.

* Tue Nov 24 2026 ZEROBUG INC <support@zerobug.invalid> - 4.3-1
- Corrected republish: Zvishavane uses the N Richards Zvishavane - 2019 table
  prefix, and both Chipinge branches use the confirmed CHIPINGE spelling.
  Chipinge Hardware connects to CHPHW-2019; the old names are only fallbacks.
- SQL authentication is requested on every branch switch again; no SQL login
  is cached or saved to disk.
- RPM download filename no longer includes the "-1" release suffix.

* Tue Nov 24 2026 ZEROBUG INC <support@zerobug.invalid> - 4.2.2-1
- Chipinge Hardware now connects to the CHPHW-2019 database (confirmed on the
  server); the old CHPHW name is kept as a fallback.
- SQL database-access failures (4060) now list every database name tried and
  explain that the name may have changed or access must be granted by the DBA.

* Tue Nov 24 2026 ZEROBUG INC <support@zerobug.invalid> - 4.2.1-1
- Fix the Zvishavane Company Information table config; accept both the
  TN Richards and N Richards table names via an automatic fallback.
- Responsive desktop UI: reflowing day cards, collapsible branch rail,
  scalable fonts, F11 full screen, smoother branch switching with one
  SQL connection and a session-only login.
- Stop and Pause now act immediately: queued receipts are cancelled, stop is
  checked between ZIMRA requests, and a partial report is saved on stop.
- The fiscal-day banner no longer claims a scan is running when the day was
  only selected for verification.
- The XAMPP dashboard and collector were removed; this is a desktop-only
  release. Assets include the source zip and SHA256SUMS.

* Mon Nov 23 2026 ZEROBUG INC <support@zerobug.invalid> - 4.2.0-1
- Live ZIMRA availability indicator: red warning with down-time, invoice
  checking blocked while fdms.zimra.co.zw is offline.
- Per-branch $Company Information offline flag with an ONLINE/OFFLINE toggle
  button (writes 1 / 0 to the offline column).

* Wed Nov 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.1.0-3
- Fix blank login dialog: grab_set() on an unmapped toplevel can raise
  "grab failed: window not viewable" on KWin/Wayland, aborting the dialog
  before its fields were built. Dialogs are now built hidden, mapped, centred
  and grabbed safely.
* Wed Nov 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.1.0-2
- Fix Requires: python3-xlsxwriter (was python3-XlsxWriter, which no Fedora
  package provides, so dnf refused to install)
- %posttrans: re-register msodbcsql18 as an odbcinst drop-in when unixODBC's
  generated /etc/odbcinst.ini has lost it
* Wed Nov 04 2026 ZEROBUG INC <support@zerobug.invalid> - 4.1.0-1
- v4.1: every fiscal day is tagged with its Reconciliation Mode (auto / manual /
  auto-close failed); dashboard, history, CSV and Excel report show it too
* Fri Oct 30 2026 ZEROBUG INC <support@zerobug.invalid> - 4.0.0-1
- v4: branch-only workflow, automatic failed fiscal day detection, new UI
