import datetime as dt, json, sys, tempfile, unittest
import contextlib, io
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import fdms_core as core
from fdms_core import *
import fdms_cli

D = dt.datetime
NAV0 = D(1753, 1, 1)

class FakeCursor:
    def __init__(self, db): self.db, self.rows, self.description = db, [], None
    def execute(self, sql, *params):
        s = " ".join(sql.split())
        self.db.log.append(s)
        if s.startswith("SET "): self.rows = []
        elif "INFORMATION_SCHEMA.COLUMNS" in s:
            self.rows = [(c,) for c in self.db.tables.get(params[0], {}).get("cols", [])]
        elif "FROM sys.tables" in s:
            self.rows = [(t,) for t in self.db.tables if t.endswith("$Fiscal Day Entry")]
        elif "NVARCHAR(255)" in s and "AS [No_]" in s:
            table = next(t for t in self.db.tables if f"[{t}]" in s)
            customers = self.db.customer_rows.get(table, [])
            if " LIKE ?" in s:
                term = str(params[0]).strip("%").casefold()
                customers = [r for r in customers if term in str(r.get("Name", "")).casefold()
                             or term in str(r.get("No_", "")).casefold()]
            elif " IN (" in s:
                wanted = {str(n).casefold() for n in params}
                customers = [r for r in customers if str(r.get("No_", "")).strip().casefold() in wanted]
            self.rows = [
                tuple(next((r[a] for a in aliases if a in r), None)
                      for aliases in core.CUSTOMER_FIELD_ALIASES.values())
                for r in customers
            ]
        elif "[FDMS Exported to Zimra]" in s or "[FDMS EPORTED TO ZIMRA]" in s:
            t = next(t for t in self.db.tables if f"[{t}]" in s)
            self.rows = [self.db.exports.get((t, str(params[0])), (0, 0, 0))]
        elif "COUNT(*)" in s:
            self.rows = [(d, n, n - 1) for d, n in self.db.counts.items() if d in params]
        elif "CAST(" in s and "NVARCHAR(MAX)" in s:
            urls = self.db.urls.get(str(params[0]), [])
            if "CLIENT CODE" in s.upper():
                t = next(t for t in self.db.tables if f"[{t}]" in s)
                self.rows = [
                    (u, self.db.client_codes.get((t, u), self.db.client_codes.get(u, "")),
                     self.db.sell_to_numbers.get((t, u), self.db.sell_to_numbers.get(u, "")),
                     self.db.invoice_numbers.get((t, u), self.db.invoice_numbers.get(u, "")),
                     self.db.total_amounts.get((t, u), self.db.total_amounts.get(u)))
                             for u in urls]
            else:
                self.rows = [(u,) for u in urls]
        elif s.startswith("UPDATE "):
            t = next(t for t in self.db.tables if f"[{t}]" in s)
            col = s.split("SET [", 1)[1].split("]", 1)[0]
            for r in self.db.tables[t]["rows"]:
                r[col] = params[0]
            self.db.updates.append((s, params))
            self.rows = []
        elif s.startswith("SELECT TOP"):
            t = next(t for t in self.db.tables if f"[{t}]" in s)
            cols = [c.strip("[] ") for c in s.split(" FROM ")[0].split("TOP ")[1].split(" ", 1)[1].split(",")]
            self.description = [(c,) for c in cols]
            self.rows = [tuple(r[c] for c in cols) for r in self.db.tables[t]["rows"]]
        else: raise AssertionError("unexpected sql: " + s)
    def fetchall(self): return self.rows
    def fetchone(self): return self.rows[0] if self.rows else None

class FakeConn:
    def __init__(self, db): self.db, self.timeout = db, 0
    def cursor(self): return FakeCursor(self.db)
    def close(self): pass

class FakeDB:
    def __init__(self, tables, counts=None, urls=None, exports=None, client_codes=None,
                 customer_rows=None, sell_to_numbers=None, invoice_numbers=None, total_amounts=None):
        self.tables, self.counts, self.urls = tables, counts or {}, urls or {}
        self.exports, self.client_codes = exports or {}, client_codes or {}
        self.customer_rows = customer_rows or {}
        self.sell_to_numbers = sell_to_numbers or {}
        self.invoice_numbers, self.total_amounts = invoice_numbers or {}, total_amounts or {}
        self.log, self.updates = [], []

def install(db):
    import pyodbc
    pyodbc.connect = lambda *a, **k: FakeConn(db)
    core.pick_driver = lambda prefer=None: prefer or "ODBC Driver 18 for SQL Server"

def text_table(statuses, name="X$Fiscal Day Entry", recon=None):
    """statuses newest first: [(day, status)]; recon: {day: raw-mode} (default Automatic)."""
    rows = []
    for i, (day, st) in enumerate(statuses):
        n = len(statuses) - i
        rows.append({"Entry No_": n, "FDMS Fiscal Day No_": day, "Fiscal Day Status": st,
                     "Reconciliation Mode": (recon or {}).get(day, "Automatic"),
                     "Opened Date": D(2026, 10, 1) + dt.timedelta(days=day - 1500), "Opened Time": D(1754, 1, 1, 6, 5),
                     "Closed Date": NAV0 if st in ("FiscalDayOpened",) else D(2026, 10, 1) + dt.timedelta(days=day - 1500),
                     "Closed Time": D(1754, 1, 1, 21, 30)})
    return {name: {"cols": ["Entry No_", "FDMS Fiscal Day No_", "Fiscal Day Status", "Reconciliation Mode",
                            "Opened Date", "Opened Time", "Closed Date", "Closed Time"], "rows": rows}}

CFG = {"db": "d", "ip": "10.0.0.1", "posted_table": "X$Posted POS Document", "fiscal_table": "X$Fiscal Day Entry"}

def sess(db, settings=None):
    install(db)
    st = Settings(Path("/nonexistent/settings.json")); st.update(sql_user="u", sql_password="p@ss}", **(settings or {}))
    return BranchSession("X", CFG, st)

class FakeResp:
    def __init__(self, code): self.status_code = code

class FakePingSession:
    def __init__(self, code=200): self.code, self.urls = code, []
    def get(self, url, **kw): self.urls.append(url); return FakeResp(self.code)
    def close(self): pass

class T(unittest.TestCase):
    def test_classify(self):
        c = classify_status
        self.assertEqual(c("FiscalDayCloseFailed"), FAILED); self.assertEqual(c("Close Day Failed"), FAILED)
        self.assertEqual(c("FiscalDayClosed"), CLOSED); self.assertEqual(c("FiscalDayOpened"), OPEN)
        self.assertEqual(c("FiscalDayCloseInitiated"), CLOSING); self.assertEqual(c("3"), UNKNOWN)
        self.assertEqual(c("3", {"3": "failed"}), FAILED); self.assertEqual(c(None), UNKNOWN)

    def test_classify_recon(self):
        c = classify_recon
        self.assertEqual(c("Automatic"), RECON_AUTO); self.assertEqual(c("Auto"), RECON_AUTO)
        self.assertEqual(c("Manual"), RECON_MANUAL); self.assertEqual(c("Auto close failed"), RECON_AUTO_FAILED)
        self.assertEqual(c("Failed to close automatically"), RECON_AUTO_FAILED)
        self.assertEqual(c("3"), RECON_UNKNOWN); self.assertEqual(c("3", {"3": "MANUAL"}), RECON_MANUAL)
        self.assertEqual(c(None), RECON_UNKNOWN)

    def test_recon_mode_read(self):
        t = text_table([(9, "FiscalDayClosed"), (8, "FiscalDayCloseFailed")], recon={8: "Auto close failed"})
        days, dec = sess(FakeDB(t)).probe()
        self.assertEqual(days[0].recon, RECON_AUTO); self.assertEqual(days[0].recon_label, "Auto")
        self.assertEqual(dec.target.recon, RECON_AUTO_FAILED); self.assertEqual(dec.target.recon_label, "Auto close failed")
        days, _ = sess(FakeDB(text_table([(5, "FiscalDayClosed")], recon={5: "1"})),
                       {"recon_map": {"1": "AUTO"}}).probe()
        self.assertEqual(days[0].recon, RECON_AUTO)    # numeric option value via recon_map

    def test_open_day_finds_previous_failed(self):
        db = FakeDB(text_table([(1530, "FiscalDayOpened"), (1529, "FiscalDayClosed"), (1528, "FiscalDayCloseFailed"),
                                (1527, "FiscalDayClosed"), (1526, "FiscalDayClosed")]), {"1528": 410, "1530": 12, "1529": 300})
        days, dec = sess(db).probe()
        self.assertEqual(dec.current.day_no, "1530"); self.assertEqual(dec.target.day_no, "1528")
        self.assertIn("still open", dec.reason); self.assertEqual(days[0].opened, D(2026, 10, 31, 6, 5))
        self.assertEqual({d.day_no: d.invoices for d in days if d.invoices}, {"1528": 410, "1529": 300, "1530": 12})

    def test_closed_day_searches_deep_history(self):
        rows = [(1540 - i, "FiscalDayCloseFailed" if i == 17 else "FiscalDayClosed") for i in range(40)]
        days, dec = sess(FakeDB(text_table(rows))).probe()
        self.assertEqual(dec.target.day_no, "1523"); self.assertFalse(dec.found_in_recent)

    def test_failed_then_fixed_is_not_failed(self):
        t = text_table([(1530, "FiscalDayClosed"), (1529, "FiscalDayClosed"), (1529, "FiscalDayCloseFailed")])
        days, dec = sess(FakeDB(t)).probe()
        self.assertEqual(len(days), 2); self.assertIsNone(dec.target); self.assertEqual(dec.level, "none")

    def test_latest_failed(self):
        _, dec = sess(FakeDB(text_table([(9, "FiscalDayCloseFailed"), (8, "FiscalDayClosed")]))).probe()
        self.assertEqual(dec.target.day_no, "9")

    def test_numeric_needs_map(self):
        t = text_table([(5, "2"), (4, "3"), (3, "3")])
        s = sess(FakeDB(t)); days, dec = s.probe()
        self.assertEqual(dec.current.state, UNKNOWN); self.assertEqual(s.unmapped_raw, {"2", "3"})
        _, dec = sess(FakeDB(t), {"status_map": {"2": "CLOSED", "3": "FAILED"}}).probe()
        self.assertEqual(dec.target.day_no, "4")

    def test_alt_and_discovered_tables(self):
        t = text_table([(2, "FiscalDayCloseFailed")], name="Y$Fiscal Day Entry")
        s = sess(FakeDB(t)); s.cfg["fiscal_table_alts"] = ["Y$Fiscal Day Entry"]
        _, dec = s.probe(); self.assertEqual(dec.target.day_no, "2")
        s2 = sess(FakeDB(t)); _, dec = s2.probe(); self.assertEqual(s2.fiscal_table, "Y$Fiscal Day Entry")  # sys.tables discovery

    def test_missing_columns_message(self):
        db = FakeDB({"X$Fiscal Day Entry": {"cols": ["Foo", "Bar"], "rows": []}})
        with self.assertRaises(BranchError) as e: sess(db).probe()
        self.assertIn("Foo, Bar", str(e.exception))

    def test_column_mapping_variants(self):
        m = map_columns(["Entry No_", "Fiscal Day No_", "Fiscal Day Status", "Open DateTime", "Close DateTime"])
        self.assertEqual((m["day_no"], m["status"], m["opened"], m["closed"]), ("Fiscal Day No_", "Fiscal Day Status", ["Open DateTime"], ["Close DateTime"]))
        m = map_columns(["Fiscal Day No_", "Fiscal Day Status", "Reconciliation Mode"])
        self.assertEqual(m["recon"], "Reconciliation Mode")
        m = map_columns(["a", "Day", "State"], {"day_no": "Day", "status": "State"}); self.assertEqual((m["day_no"], m["status"]), ("Day", "State"))

    def test_password_scrubbed_and_readonly(self):
        db = FakeDB(text_table([(1, "x")])); s = sess(db); s.connect()
        self.assertNotIn("p@ss", s.safe(Exception("login failed pwd p@ss}at 10.0.0.1")))
        self.assertNotIn("10.0.0.1", s.safe(Exception("cannot reach 10.0.0.1")))
        self.assertTrue(any("READ UNCOMMITTED" in x for x in db.log))
        self.assertTrue(all("NOLOCK" in x for x in db.log if x.startswith("SELECT TOP")))

    def test_urls_and_report(self):
        db = FakeDB({**text_table([(1, "x")]),
                     CFG["posted_table"]: {"cols": ["FDMS Fiscal Day No_", "FDMS QR Code", "Client Code",
                                                    "Sell-to_Buy-from No_"],
                                           "rows": []}},
                    urls={"1": ["fdms.zimra.co.zw/abc", " ", "def"]},
                    client_codes={"fdms.zimra.co.zw/abc": "C100"})
        self.assertEqual(sess(db).qr_urls("1"), ["fdms.zimra.co.zw/abc", "def"])
        res = [{"URL": "https://x/1", "Status": "PASS", "Detail": "Verified", "Type": "INVOICE", "Valid": True},
               {"URL": "https://x/2", "Status": "FAIL", "Detail": "Bad VAT", "Type": "INVOICE",
                "Valid": False, "Client Code": "C200", "No_": "C200", "Name": "Acme Hardware",
                "Phone Number": "+263 77 123 4567", "E-Mail": "accounts@example.test",
                "Currency Code": "USD", "VAT Registration No_": "VAT-101",
                "Taxpayer Identification No_": "TIN-202", "Exempt LE KYC Documents": "1",
                "LE KYC Exemption": "Exempt", "Customer Match": "Found",
                "Invoice Number": "SYS-INV-200", "Total Amount": "1234.5"},
               {"URL": "https://x/3", "Status": "PASS", "Detail": "Verified", "Type": "NOTE", "Valid": True}]
        p = core.write_report(Path("/tmp/claude-0/rep.xlsx"), "Karoi", "9", res,
                              {"ZIMRA submission": "NOT SUBMITTED (2 invoice(s))", "Not exported": "2"})
        import openpyxl; wb = openpyxl.load_workbook(p)
        self.assertEqual(wb.sheetnames, ["SUMMARY", "INVALID_INVOICES", "VALID_INVOICES", "CREDIT_DEBIT_NOTES"])
        self.assertEqual(wb["INVALID_INVOICES"]["A1"].value, "CLIENT CODE")
        self.assertEqual(wb["INVALID_INVOICES"]["A2"].value, "C200")
        self.assertEqual(wb["INVALID_INVOICES"]["B2"].value, "SYS-INV-200")
        self.assertEqual(wb["INVALID_INVOICES"]["D2"].value, "Acme Hardware")
        self.assertEqual(wb["INVALID_INVOICES"]["C1"].value, "Customer No_")
        self.assertEqual(wb["INVALID_INVOICES"]["G1"].value, "Currency Code")
        self.assertEqual(wb["INVALID_INVOICES"]["H1"].value, "Total Amount")
        self.assertEqual(wb["INVALID_INVOICES"]["H2"].value, 1234.5)
        self.assertEqual(wb["INVALID_INVOICES"]["H2"].data_type, "n")
        self.assertEqual(wb["INVALID_INVOICES"]["J2"].value, "TIN-202")
        self.assertEqual(wb["INVALID_INVOICES"]["M2"].value, "Bad VAT")
        headers = [cell.value for cell in wb["INVALID_INVOICES"][1]]
        self.assertNotIn("Exempt LE KYC Documents", headers)
        self.assertNotIn("LE KYC Exemption", headers)
        self.assertNotIn("Customer Match", headers)
        self.assertEqual(wb["VALID_INVOICES"]["A1"].value, "CLIENT CODE")
        summary = {r[0].value: r[1].value for r in wb["SUMMARY"].iter_rows(min_row=1)}
        self.assertEqual(summary["ZIMRA submission"], "NOT SUBMITTED (2 invoice(s))")
        self.assertEqual(summary["Not exported"], "2")

    def test_company_offline_toggle(self):
        table = "X$Company Information"
        db = FakeDB({table: {"cols": ["Name", "offline"], "rows": [{"Name": "X", "offline": 0}]}})
        s = sess(db)
        self.assertEqual(s.company_table, table)
        self.assertEqual(company_table_name({"fiscal_table": "Y$Fiscal Day Entry"}), "Y$Company Information")
        self.assertFalse(s.company_offline())
        s.set_company_offline(True)
        self.assertTrue(s.company_offline())
        self.assertTrue(any("SET [offline] = ?" in x[0] and x[1] == (1,) for x in db.updates))
        s.set_company_offline(False)
        self.assertFalse(s.company_offline())
        self.assertTrue(any(x[1] == (0,) for x in db.updates))
        with self.assertRaises(BranchError) as e:
            sess(FakeDB(text_table([(1, "x")]))).company_offline()
        self.assertIn("not found", str(e.exception))

    def test_company_table_alternate(self):
        cfg = {**CFG, "company_table": "X$Company Information",
               "company_table_alts": ["Y$Company Information"]}
        db = FakeDB({"Y$Company Information": {"cols": ["offline"], "rows": [{"offline": 1}]}})
        install(db)
        st = Settings(Path("/nonexistent/settings.json")); st.update(sql_user="u", sql_password="p")
        s = BranchSession("X", cfg, st)
        self.assertTrue(s.company_offline())
        self.assertEqual(s.company_table, "Y$Company Information")

    def test_ping_zimra(self):
        s = FakePingSession(200)
        r = core.ping_zimra(s, timeout=1)
        self.assertTrue(r["online"]); self.assertIn("fdms.zimra.co.zw", s.urls[0])
        self.assertFalse(core.ping_zimra(FakePingSession(503), timeout=1)["online"])
        class Bad:
            def get(self, *a, **k): raise OSError("no network")
        self.assertFalse(core.ping_zimra(Bad(), timeout=1)["online"])

    def test_branches_file(self):
        b = core.load_branches(Path(__file__).resolve().parents[1] / "app" / "branches.json")
        self.assertEqual(len(b), 29)
        for v in b.values():
            self.assertTrue(v["fiscal_table"].endswith("$Fiscal Day Entry") and v["ip"])
            self.assertTrue(v["company_table"].endswith("$Company Information"))
            derived = v["fiscal_table"].rsplit("$", 1)[0] + "$Company Information"
            self.assertIn(derived, [v["company_table"]] + v.get("company_table_alts", []))

    def test_zvishavane_company_table(self):
        b = core.load_branches(Path(__file__).resolve().parents[1] / "app" / "branches.json")
        z = b["Zvishavane"]
        self.assertEqual(z["db"], "ZVISH-2019")
        self.assertEqual(z["company_table"], "N Richards Zvishavane - 2019$Company Information")
        self.assertEqual(z["posted_table"], "N Richards Zvishavane - 2019$Posted POS Document")
        self.assertEqual(z["fiscal_table"], "N Richards Zvishavane - 2019$Fiscal Day Entry")
        self.assertIn("TN Richards Zvishavane - 2019$Company Information",
                      z.get("company_table_alts", []))

    def test_branch_json_matches_company_config_txt(self):
        import re
        root = Path(__file__).resolve().parents[1]
        txt = (root / "BRANCH_CONFIGs  on  company information table.txt").read_text()
        found = re.findall(r'"([^"]+)"\s*:\s*\{\s*"db"\s*:\s*"([^"]+)"\s*,\s*"table"\s*:\s*"([^"]+)"', txt)
        self.assertGreaterEqual(len(found), 27)
        branches = core.load_branches(root / "app" / "branches.json")
        self.assertNotIn("Chinge Hardware", branches)
        self.assertNotIn("Chinge Wholesale", branches)
        for name, db, table in found:
            cfg = branches[name]
            self.assertEqual(cfg["db"], db, name)
            self.assertEqual(cfg["company_table"], table, name)
            prefix = table.rsplit("$", 1)[0]
            self.assertEqual(cfg["fiscal_table"], prefix + "$Fiscal Day Entry", name)
            self.assertEqual(cfg["posted_table"], prefix + "$Posted POS Document", name)

    def test_chipinge_config_from_txt_files(self):
        b = core.load_branches(Path(__file__).resolve().parents[1] / "app" / "branches.json")
        h, w = b["Chipinge Hardware"], b["Chipinge Wholesale"]
        self.assertEqual(h["db"], "CHPHW-2019")
        self.assertIn("CHPHW", h.get("db_alts", []))
        self.assertEqual(w["db"], "CHWS-2024")
        self.assertIn("CHIPWS-2024", w.get("db_alts", []))
        for cfg in (h, w):
            self.assertTrue(cfg["company_table"].startswith("N RICHARDS CHIPINGE "))
            self.assertTrue(cfg["fiscal_table"].startswith("N RICHARDS CHIPINGE "))
            self.assertTrue(cfg["posted_table"].startswith("N RICHARDS CHIPINGE "))
            self.assertIn("CHINGE", " ".join(cfg.get("company_table_alts", [])
                                             + cfg.get("fiscal_table_alts", [])))
        self.assertEqual(h["ip"], "10.10.58.2")

    def test_verified_branch_table_names(self):
        """Exact names confirmed with the user for the three corrected branches."""
        b = core.load_branches(Path(__file__).resolve().parents[1] / "app" / "branches.json")
        expected = {
            "Zvishavane": ("N Richards Zvishavane - 2019", "N Richards Zvishavane - 2019"),
            "Chipinge Hardware": ("N RICHARDS CHIPINGE HW - 2019", "N RICHARDS CHIPINGE HW - 2019"),
            "Chipinge Wholesale": ("N RICHARDS CHIPINGE WS - 2024", "N RICHARDS CHIPINGE WS - 2024"),
        }
        for name, (posted_prefix, company_prefix) in expected.items():
            cfg = b[name]
            self.assertEqual(cfg["posted_table"], posted_prefix + "$Posted POS Document", name)
            self.assertEqual(cfg["company_table"], company_prefix + "$Company Information", name)
            self.assertEqual(cfg["fiscal_table"], posted_prefix + "$Fiscal Day Entry", name)
        self.assertEqual(b["Chipinge Hardware"]["db"], "CHPHW-2019")
        # Historical posted-table names stay available so the submission check
        # cannot be disabled by the prefix correction.
        self.assertIn("TN Richards Zvishavane - 2019$Posted POS Document",
                      b["Zvishavane"].get("posted_table_alts", []))
        for name, old in (("Chipinge Hardware", "N RICHARDS CHINGE HW - 2019$Posted POS Document"),
                          ("Chipinge Wholesale", "N RICHARDS CHINGE WS - 2024$Posted POS Document")):
            self.assertIn(old, b[name].get("posted_table_alts", []))

    def test_reason_does_not_claim_a_scan_is_running(self):
        """A selected day must not be described as 'scanning' - no scan was started."""
        cases = [
            [(9, "FiscalDayCloseFailed"), (8, "FiscalDayClosed")],
            [(9, "FiscalDayOpened"), (8, "FiscalDayCloseFailed")],
            [(9, "FiscalDayClosed"), (8, "FiscalDayCloseFailed")],
        ]
        for rows in cases:
            _, dec = sess(FakeDB(text_table(rows))).probe()
            self.assertIsNotNone(dec.target)
            self.assertNotIn("scanning it", dec.reason.lower())
            self.assertIn("press scan", dec.reason.lower())

    def test_driver_override_and_tls_guidance(self):
        self.assertTrue(core.is_tls_error(Exception("SSL provider: unsupported protocol")))
        self.assertFalse(core.is_tls_error(Exception("Login failed for user")))
        s = sess(FakeDB(text_table([])))
        s.cfg["odbc_driver"] = "ODBC Driver 17 for SQL Server"
        cs = s._conn_str("JERERA-2024")
        self.assertIn("ODBC Driver 17 for SQL Server", cs)
        msg = s.safe(Exception("[08001] SSL provider: unsupported protocol"))
        self.assertIn("TLS guidance", msg)
        self.assertNotIn("10.", msg)

    def test_db_access_guidance(self):
        self.assertTrue(core.is_db_access_error(Exception("Cannot open database 'CHPHW' (4060)")))
        self.assertFalse(core.is_db_access_error(Exception("Login failed for user 'u'")))
        s = sess(FakeDB(text_table([])))
        msg = s.safe(Exception("Cannot open database 'CHPHW' requested by the login. (4060)"))
        self.assertIn("Database access", msg)
        self.assertIn("Tried: d", msg)         # database names tried are shown, IP is not
        self.assertNotIn("10.", msg)

    def test_settings_save_never_writes_sql_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            s = core.Settings(Path(d) / "settings.json")
            s["sql_user"] = "sa"
            s["sql_password"] = "SuperSecret"
            s.save()
            saved = json.loads((Path(d) / "settings.json").read_text())
            self.assertNotIn("sql_user", saved)
            self.assertNotIn("sql_password", saved)
            self.assertNotIn("SuperSecret", (Path(d) / "settings.json").read_text())
            # Old settings files with a saved password are ignored too.
            (Path(d) / "settings.json").write_text(
                json.dumps({"sql_user": "old", "sql_password": "OldSecret"}))
            loaded = core.Settings(Path(d) / "settings.json")
            self.assertFalse(loaded.configured)

    def test_verify_receipt_honours_stop(self):
        from threading import Event
        stop = Event()

        class StopSession:
            def __init__(self): self.calls = 0; self.text = "INVOICE IS VALID"
            def get(self, url, **kw):
                self.calls += 1
                stop.set()                      # user hits Stop while request is in flight
                class R: pass
                r = R(); r.text = self.text
                return r

        s = StopSession()
        res = core.verify_receipt(s, "https://fdms.zimra.co.zw/Receipt/VerifyReceipt?code=ABC", stop=stop)
        self.assertEqual(res["Status"], "STOP")
        self.assertFalse(res["Valid"])
        self.assertEqual(s.calls, 1)             # must not start the follow-up request

    def test_verify_receipt_never_accepts_ambiguous_pages(self):
        class Resp:
            def __init__(self, text): self.text = text
        class S:
            def __init__(self, text): self.text = text
            def get(self, url, **kw): return Resp(self.text)
        cases = [
            ("INVOICE IS INVALID", "FAIL", False),
            ("Receipt NOT FOUND. Enter a valid receipt number", "FAIL", False),
            ("VALIDATION ERRORS: receipt was not submitted", "FAIL", False),
            ("INVOICE IS VALID", "PASS", True),
            ("INVOICE IS VALID. If you believe it is invalid, contact support", "PASS", True),
        ]
        for text, status, valid in cases:
            with self.subTest(text=text):
                r = core.verify_receipt(S(text), "https://fdms.zimra.co.zw/abc")
                self.assertEqual(r["Status"], status)
                self.assertEqual(r["Valid"], valid)

    def _session_with_posted_tables(self, db, primary, alts):
        install(db)
        st = Settings(Path("/nonexistent/settings.json"))
        st.update(sql_user="u", sql_password="p")
        cfg = dict(CFG, posted_table=primary, posted_table_alts=alts)
        return BranchSession("X", cfg, st)

    def test_export_check_uses_alternate_posted_table(self):
        db = FakeDB({
            "NEW$Posted POS Document": {"cols": ["FDMS Fiscal Day No_", "FDMS QR Code"], "rows": []},
            "OLD$Posted POS Document": {"cols": ["FDMS Fiscal Day No_", "FDMS QR Code",
                                                  "FDMS Exported to Zimra"], "rows": []},
        }, exports={("OLD$Posted POS Document", "7"): (10, 0, 10)})
        s = self._session_with_posted_tables(db, "NEW$Posted POS Document", ["OLD$Posted POS Document"])
        res = s.check_zimra_export("7")
        self.assertTrue(res["checked"])
        self.assertFalse(res["ok"])
        self.assertEqual(res["not_exported"], 10)
        self.assertEqual(res["table"], "OLD$Posted POS Document")

    def test_export_check_blocks_even_one_unsubmitted_invoice(self):
        db = FakeDB({"X$Posted POS Document": {"cols": ["FDMS Fiscal Day No_", "FDMS Exported to Zimra"], "rows": []}},
                    exports={("X$Posted POS Document", "7"): (10, 9, 0)})
        s = self._session_with_posted_tables(db, "X$Posted POS Document", [])
        res = s.check_zimra_export("7")
        self.assertTrue(res["checked"])
        self.assertFalse(res["ok"])           # 9 of 10 exported is NOT enough
        self.assertEqual(res["not_exported"], 1)

    def test_export_check_recognizes_actual_eported_column_name(self):
        table = "X$Posted POS Document"
        db = FakeDB({table: {"cols": ["FDMS Fiscal Day No_", "FDMS EPORTED TO ZIMRA"], "rows": []}},
                    exports={(table, "7"): (3, 2, 1)})
        res = self._session_with_posted_tables(db, table, []).check_zimra_export("7")
        self.assertTrue(res["checked"])
        self.assertFalse(res["ok"])
        self.assertEqual(res["not_exported"], 1)
        self.assertEqual(res["column"], "FDMS EPORTED TO ZIMRA")
        self.assertIn("[FDMS EPORTED TO ZIMRA]", db.log[-1])

    def test_qr_invoice_rows_include_client_codes(self):
        table = "X$Posted POS Document"
        db = FakeDB({table: {"cols": ["FDMS Fiscal Day No_", "FDMS QR Code", "Client Code",
                                      "Sell-to_Buy-from No_", "No_", "Amount Including VAT"], "rows": []}},
                    urls={"7": ["https://fdms.zimra.co.zw/one", "https://fdms.zimra.co.zw/two"]},
                    client_codes={(table, "https://fdms.zimra.co.zw/one"): "CLIENT-1",
                                  (table, "https://fdms.zimra.co.zw/two"): "CLIENT-2"},
                    sell_to_numbers={(table, "https://fdms.zimra.co.zw/one"): "CUSTOMER-1",
                                     (table, "https://fdms.zimra.co.zw/two"): "CUSTOMER-2"},
                    invoice_numbers={(table, "https://fdms.zimra.co.zw/one"): "SYS-INV-1",
                                     (table, "https://fdms.zimra.co.zw/two"): "SYS-INV-2"},
                    total_amounts={(table, "https://fdms.zimra.co.zw/one"): 105.75,
                                   (table, "https://fdms.zimra.co.zw/two"): 250})
        rows = self._session_with_posted_tables(db, table, []).qr_invoices("7")
        self.assertEqual(rows, [
            {"URL": "https://fdms.zimra.co.zw/one", "Client Code": "CLIENT-1",
             "Sell-to_Buy-from No_": "CUSTOMER-1", "Invoice Number": "SYS-INV-1",
             "Total Amount": "105.75"},
            {"URL": "https://fdms.zimra.co.zw/two", "Client Code": "CLIENT-2",
             "Sell-to_Buy-from No_": "CUSTOMER-2", "Invoice Number": "SYS-INV-2",
             "Total Amount": "250"},
        ])
        self.assertTrue(any("CAST([No_] AS NVARCHAR(MAX))" in sql and "[Amount Including VAT]" in sql
                            for sql in db.log))

    def test_customer_lookup_and_invoice_enrichment(self):
        table = "X$Customer"
        customer = {
            "No_": " client-1 ", "Name": "Acme Hardware", "Phone No_": "+263 77 123 4567",
            "E-Mail": "accounts@example.test", "Currency Code": "USD",
            "VAT Registration No_": "VAT-101", "Taxpayer Identification No_": "TIN-202",
            "Exempt LE KYC Documents": "1",
        }
        db = FakeDB({table: {"cols": list(customer), "rows": []}}, customer_rows={table: [customer]})
        s = self._session_with_posted_tables(db, "X$Posted POS Document", [])
        found = s.search_customers("acme")
        self.assertEqual(found[0]["No_"], "client-1")
        self.assertEqual(found[0]["LE KYC Exemption"], "Exempt")
        self.assertEqual(core.kyc_exemption_label(0), "Not exempt")
        invoices = [{"URL": "https://receipt/1", "Client Code": "POS-CODE-DIFFERENT",
                     "Sell-to_Buy-from No_": "CLIENT-1 "}]
        self.assertEqual(s.enrich_invoice_customers(invoices), "")
        self.assertEqual(invoices[0]["Taxpayer Identification No_"], "TIN-202")
        self.assertEqual(invoices[0]["Customer Match"], "Found")
        self.assertTrue(any(
            "UPPER(LTRIM(RTRIM(CAST([No_] AS NVARCHAR(255))))) IN (UPPER(?))" in sql
            for sql in db.log
        ))

    def test_export_check_finds_data_in_historical_table_when_primary_is_empty(self):
        cols = ["FDMS Fiscal Day No_", "FDMS QR Code", "FDMS Exported to Zimra"]
        db = FakeDB({"NEW$Posted POS Document": {"cols": cols, "rows": []},
                     "OLD$Posted POS Document": {"cols": cols, "rows": []}},
                    exports={("OLD$Posted POS Document", "7"): (3, 0, 3)})
        s = self._session_with_posted_tables(db, "NEW$Posted POS Document", ["OLD$Posted POS Document"])
        res = s.check_zimra_export("7")
        self.assertFalse(res["ok"])
        self.assertEqual(res["table"], "OLD$Posted POS Document")
        self.assertEqual(s.posted_table, "OLD$Posted POS Document")  # QR reads follow the data

    def test_posted_table_falls_back_to_historical_name(self):
        db = FakeDB({"OLD$Posted POS Document": {"cols": ["FDMS QR Code"], "rows": []}})
        s = self._session_with_posted_tables(db, "NEW$Posted POS Document", ["OLD$Posted POS Document"])
        s.connect()
        self.assertEqual(s.posted_table, "OLD$Posted POS Document")

    def test_export_check_reports_unverifiable_instead_of_silently_passing(self):
        db = FakeDB({"X$Posted POS Document": {"cols": ["FDMS Fiscal Day No_"], "rows": []}})
        s = self._session_with_posted_tables(db, "X$Posted POS Document", [])
        res = s.check_zimra_export("7")
        self.assertFalse(res["checked"])
        self.assertFalse(res["ok"])
        self.assertIn("FDMS Eported to Zimra", res["error"])

    def test_cli_does_not_read_or_scan_receipts_when_export_status_is_unavailable(self):
        class FakeSettings:
            configured = True
            def __getitem__(self, key):
                return {"history_days": 5, "workers": 2}.get(key)

        class FakeSession:
            closed = False
            receipts_read = False
            def probe(self):
                return [], type("Decision", (), {"reason": "selected", "target": None})()
            def check_zimra_export(self, _day):
                return {"ok": False, "checked": False, "error": "flag unavailable"}
            def qr_invoices(self, _day):
                self.receipts_read = True
                raise AssertionError("receipts must not be read without verified submission")
            def close(self):
                self.closed = True

        sess_ = FakeSession()
        stderr = io.StringIO()
        with patch.object(core, "load_branches", return_value={"X": {}}), \
             patch.object(core, "Settings", return_value=FakeSettings()), \
             patch.object(core, "BranchSession", return_value=sess_), \
             contextlib.redirect_stderr(stderr):
            result = fdms_cli.main(["scan", "X", "--day", "7"])
        self.assertEqual(result, 4)
        self.assertTrue(sess_.closed)
        self.assertFalse(sess_.receipts_read)
        self.assertIn("No receipts were scanned", stderr.getvalue())

if __name__ == "__main__": unittest.main(verbosity=1)
