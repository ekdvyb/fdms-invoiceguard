# FDMS InvoiceGuard v4.9

v4.9 adds fiscal-day history search: enter a day number, select it from the loaded history, then scan it with the existing review flow. Invoice reports include the system invoice number and total amount beside the currency code; Customer Match and KYC exemption columns are omitted. The v4.8 invoice-to-customer matching fix remains in place: customer properties come from the Customer record whose `No_` matches Posted POS Document's `Sell-to_Buy-from No_`, while `Client Code` remains separately included in invoice reports. Matching trims surrounding spaces and ignores case. The large customer details window, v4.6 ZIMRA submission safeguards, customer lookup, invoice reports, and responsive interface remain in place.

## Submission check

- Recognizes both `FDMS EPORTED TO ZIMRA` and `FDMS Exported to Zimra` in Posted POS Document tables.
- A value of `1` means submitted; `0` means not submitted. If any invoice for the selected day is not exported, the scan is blocked.
- If the app cannot read the submission flag, it blocks the scan and reports the table/column problem. It no longer proceeds with receipt checks when submission status is unknown.

## Customer lookup and reports

- Each branch configuration now includes its `$Customer` table and any table-name fallbacks.
- The **Customers** lookup searches customer names or numbers in the selected branch while typing. It only issues read-only SQL queries.
- Invoice customer details are joined through `Sell-to_Buy-from No_` → Customer `No_`.
- Customer cards show `No_`, name, phone, email, currency code, VAT Registration No_, Taxpayer Identification No_, and LE KYC exemption.
- Open a large customer detail window from the selected search result using **Full customer details** or double-click.
- Selecting a failed invoice's **View customer card** action searches by its client code.
- Valid and invalid invoice report sheets include the client code, system invoice number, customer details, currency code, and total amount; Customer Match and KYC exemption fields are not included. The report summary records the customer table and whether lookup was complete.
- On the customer card, `Exempt LE KYC Documents` value `0` means **Not exempt**; `1` means **Exempt**.

## Packages

| Platform | File |
|---|---|
| Windows 10/11 x64 | `FDMS_InvoiceGuard_Setup_4.9.exe` |
| Debian / Ubuntu | `fdms-invoiceguard_4.9_all.deb` |
| Fedora / RHEL / Rocky / Alma | `fdms-invoiceguard-4.9.noarch.rpm` |
| Full source snapshot | `FDMS_InvoiceGuard_v4.9_source.zip` |
| Checksums | `SHA256SUMS` |

## Install

- **Windows:** run the installer. It upgrades earlier 4.x installations in place.
- **Debian/Ubuntu:** `sudo apt install ./fdms-invoiceguard_4.9_all.deb`, then run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.
- **Fedora/RHEL:** `sudo dnf install ./fdms-invoiceguard-4.9.noarch.rpm`, then run `sudo /usr/share/doc/fdms-invoiceguard/install-odbc-driver.sh`.

Requires Python 3.10+ on Windows; Linux packages install their Python dependencies. A SQL login and Microsoft ODBC Driver 18 for SQL Server are required. Customer queries use read-only SQL and `NOLOCK`; the app does not modify the Customer table.

## Verification

- Automated tests cover export flag variants and blocking, customer table resolution/search, exemption mapping, and customer details in invoice reports.
- Real SQL Server and live ZIMRA endpoints are not exercised in CI.
