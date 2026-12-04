"""FDMS InvoiceGuard command line - headless servers, scripting, support.

  fdms-invoiceguard-cli list
  fdms-invoiceguard-cli probe  "Karoi"              # which fiscal day needs checking?
  fdms-invoiceguard-cli scan   "Karoi" [--day 1523]  # verify and write the xlsx report
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fdms_core as core


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fdms-invoiceguard-cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for n in ("probe", "scan"):
        p = sub.add_parser(n)
        p.add_argument("branch")
    sub.choices["scan"].add_argument("--day")
    sub.choices["scan"].add_argument("--out")
    a = ap.parse_args(argv)

    branches, st = core.load_branches(), core.Settings()
    if a.cmd == "list":
        print("\n".join(sorted(branches)))
        return 0
    name = next((b for b in branches if b.lower() == a.branch.lower()), None)
    if not name:
        print(f"Unknown branch '{a.branch}'. Use 'list'.", file=sys.stderr)
        return 2
    if not st.configured:
        print(f"SQL login not set. Edit {st.user_path} (sql_user / sql_password).", file=sys.stderr)
        return 2
    sess = core.BranchSession(name, branches[name], st, lambda m, t="info": print(f"  [{t}] {m}"))
    chk: dict = {}
    try:
        days, dec = sess.probe()
        print(f"{name}: {dec.reason}")
        for d in days[: st["history_days"]]:
            mark = "  <== scan" if dec.target and d.day_no == dec.target.day_no else ""
            inv = "-" if d.invoices is None else d.invoices
            print(f"  day {d.day_no:>8}  {d.label:<13} recon {d.recon_label:<16} opened {d.opened or '-'}  "
                  f"closed {d.closed or '-'}  invoices {inv}{mark}")
        if a.cmd == "probe":
            return 0 if dec.target else 1
        day = a.day or (dec.target.day_no if dec.target else None)
        if not day:
            print("Nothing to scan.")
            return 1
        chk = sess.check_zimra_export(day)
        if chk.get("checked") is False:
            print("ERROR: Could not verify whether invoices for fiscal day "
                  f"{day} were sent to ZIMRA. No receipts were scanned. "
                  f"{chk.get('error', '')}", file=sys.stderr)
            return 4
        if not chk.get("ok"):
            print(f"ERROR: {chk.get('not_exported')} invoice(s) for fiscal day {day} have NOT been submitted "
                  "to ZIMRA. Export them first, then scan again.", file=sys.stderr)
            return 4
        invoices = sess.qr_invoices(day)
        customer_warning = sess.enrich_invoice_customers(invoices)
        if customer_warning:
            print(f"WARNING: Customer details are incomplete: {customer_warning}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print("ERROR:", sess.safe(e), file=sys.stderr)
        return 3
    finally:
        sess.close()
    print(f"Verifying {len(invoices)} receipts for day {day}...")
    s = core.make_session()

    def verify(invoice):
        result = core.verify_receipt(s, invoice["URL"])
        if result is not None:
            for field in ("Client Code",) + core.CUSTOMER_REPORT_FIELDS + ("Customer Match",):
                result[field] = invoice.get(field, "")
        return result

    with ThreadPoolExecutor(max_workers=int(st["workers"])) as ex:
        res = list(ex.map(verify, invoices))
    out = Path(a.out) if a.out else Path(st["report_dir"] or core.default_report_dir()) / f"ZIMRA_Audit_{name.replace(' ', '_')}_Day_{day}.xlsx"
    chosen = next((d for d in days if d.day_no == str(day)), None)
    meta = {"Reconciliation mode": chosen.recon_label if chosen else ""}
    if chk.get("checked"):
        meta["ZIMRA submission"] = "All submitted" if chk.get("ok") else f"NOT SUBMITTED ({chk.get('not_exported')} invoice(s))"
        meta["Exported to ZIMRA"] = f"{chk.get('exported', 0)} of {chk.get('total', 0)}"
        meta["Not exported"] = str(chk.get("not_exported", 0))
        meta["Posted POS table"] = chk.get("table", "")
        meta["Customer table"] = sess.customer_table
        meta["Customer lookup"] = "Complete" if not customer_warning else "Incomplete"
        if customer_warning:
            meta["Customer lookup details"] = customer_warning
    else:
        meta["ZIMRA submission"] = "UNVERIFIED - submission flag unreadable"
    core.write_report(out, name, day, res, meta)
    bad = sum(1 for r in res if not r["Valid"])
    print(f"Valid {len(res) - bad}  Invalid {bad}  ->  {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
