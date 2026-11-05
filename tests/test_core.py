import datetime as dt, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import fdms_core as core
from fdms_core import *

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
        elif "COUNT(*)" in s:
            self.rows = [(d, n, n - 1) for d, n in self.db.counts.items() if d in params]
        elif "CAST(" in s and "NVARCHAR(MAX)" in s:
            self.rows = [(u,) for u in self.db.urls.get(params[0], [])]
        elif s.startswith("SELECT TOP"):
            t = next(t for t in self.db.tables if f"[{t}]" in s)
            cols = [c.strip("[] ") for c in s.split(" FROM ")[0].split("TOP ")[1].split(" ", 1)[1].split(",")]
            self.description = [(c,) for c in cols]
            self.rows = [tuple(r[c] for c in cols) for r in self.db.tables[t]["rows"]]
        else: raise AssertionError("unexpected sql: " + s)
    def fetchall(self): return self.rows

class FakeConn:
    def __init__(self, db): self.db, self.timeout = db, 0
    def cursor(self): return FakeCursor(self.db)
    def close(self): pass

class FakeDB:
    def __init__(self, tables, counts=None, urls=None):
        self.tables, self.counts, self.urls, self.log = tables, counts or {}, urls or {}, []

def install(db):
    import pyodbc
    pyodbc.connect = lambda *a, **k: FakeConn(db)
    core.pick_driver = lambda: "ODBC Driver 18 for SQL Server"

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
        db = FakeDB(text_table([(1, "x")]), urls={"1": ["fdms.zimra.co.zw/abc", " ", "def"]})
        self.assertEqual(sess(db).qr_urls("1"), ["fdms.zimra.co.zw/abc", "def"])
        res = [{"URL": "https://x/1", "Status": "PASS", "Detail": "Verified", "Type": "INVOICE", "Valid": True},
               {"URL": "https://x/2", "Status": "FAIL", "Detail": "Bad VAT", "Type": "INVOICE", "Valid": False},
               {"URL": "https://x/3", "Status": "PASS", "Detail": "Verified", "Type": "NOTE", "Valid": True}]
        p = core.write_report(Path("/tmp/claude-0/rep.xlsx"), "Karoi", "9", res)
        import openpyxl; wb = openpyxl.load_workbook(p)
        self.assertEqual(wb.sheetnames, ["SUMMARY", "INVALID_INVOICES", "VALID_INVOICES", "CREDIT_DEBIT_NOTES"])
        self.assertEqual(wb["INVALID_INVOICES"]["C2"].value, "Bad VAT")

    def test_branches_file(self):
        b = core.load_branches(Path(__file__).resolve().parents[1] / "app" / "branches.json")
        self.assertEqual(len(b), 29); self.assertTrue(all(v["fiscal_table"].endswith("$Fiscal Day Entry") and v["ip"] for v in b.values()))


class TestSync(unittest.TestCase):
    def test_collector_copy_in_sync(self):
        import filecmp
        r = Path(__file__).resolve().parents[1]
        self.assertTrue(filecmp.cmp(r/"app/fdms_core.py", r/"dashboard/collector/fdms_core.py", shallow=False))
        self.assertTrue(filecmp.cmp(r/"app/branches.json", r/"dashboard/collector/branches.json", shallow=False))

if __name__ == "__main__": unittest.main(verbosity=1)
