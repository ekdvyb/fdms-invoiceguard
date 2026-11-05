"""Run the real collector against MariaDB with simulated branch SQL servers."""
import datetime as dt, random, sys, re, json, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests")); sys.path.insert(0, str(ROOT / "dashboard" / "collector"))
import test_core as tc, fdms_core as core, collector, pyodbc

random.seed(7)
branches = core.load_branches(ROOT / "dashboard" / "collector" / "branches.json")
names = sorted(branches); today = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
servers = {}
for i, n in enumerate(names):
    cfg = branches[n]; cur_day = 1500 + i * 7
    n_days = 60; rows = []; counts = {}
    scenario = "ok"
    if i % 9 == 2: scenario = "failed_old"
    if i % 9 == 5: scenario = "open_overdue"
    if i == 11: scenario = "down"
    if i % 9 == 7: scenario = "open"
    if i == 20: scenario = "failed_latest"
    for k in range(n_days):                       # k=0 newest
        day = cur_day - k
        st = "FiscalDayClosed"; opened = today - dt.timedelta(days=k) + dt.timedelta(hours=6, minutes=random.randint(0, 40))
        closed = opened + dt.timedelta(hours=15, minutes=random.randint(0, 50))
        if k == 0 and scenario in ("open", "open_overdue"):
            st = "FiscalDayOpened"; closed = tc.NAV0
            if scenario == "open_overdue": opened -= dt.timedelta(days=1, hours=3)
        if scenario == "failed_old" and k in (3, 17): st = "FiscalDayCloseFailed"
        if scenario == "failed_latest" and k == 0: st = "FiscalDayCloseFailed"
        rows.append({"Entry No_": cur_day * 2 - k, "FDMS Fiscal Day No_": day, "Fiscal Day Status": st,
                     "Opened Date": opened, "Opened Time": dt.datetime(1754, 1, 1, opened.hour, opened.minute),
                     "Closed Date": closed if closed != tc.NAV0 else tc.NAV0, "Closed Time": dt.datetime(1754, 1, 1, closed.hour, closed.minute)})
        counts[str(day)] = int(random.gauss(420, 130)) if k else int(random.gauss(190, 60))
        counts[str(day)] = max(counts[str(day)], 12)
    servers[cfg["ip"]] = (scenario, tc.FakeDB({cfg["fiscal_table"]: {"cols": ["Entry No_", "FDMS Fiscal Day No_", "Fiscal Day Status", "Opened Date", "Opened Time", "Closed Date", "Closed Time"], "rows": rows}}, counts))

def fake_connect(cs, *a, **k):
    ip = re.search(r"SERVER=([^;]+)", cs).group(1)
    sc, db = servers[ip]
    if sc == "down": raise pyodbc.Error("08001", f"[08001] [Microsoft][ODBC Driver 18] TCP Provider: Timeout error [258]. Could not open a connection to SQL Server [{ip}]")
    return tc.FakeConn(db)
pyodbc.connect = fake_connect; core.pick_driver = lambda: "ODBC Driver 18 for SQL Server"
cfg = collector.load_config(Path(sys.argv[1]))
collector.init_schema(cfg)
sys.exit(collector.run(cfg, names, None, "test"))
