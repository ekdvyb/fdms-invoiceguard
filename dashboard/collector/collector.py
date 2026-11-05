"""
FDMS InvoiceGuard - dashboard collector
Pulls fiscal-day status + invoice counts from the branch SQL servers into the XAMPP MySQL database.

  python collector.py --check                    environment diagnostics (JSON)
  python collector.py --init                     create tables
  python collector.py                            pull every branch (CLI / Task Scheduler)
  python collector.py --branches Karoi,Gweru     pull some branches
  python collector.py --run-id 12                (used by the dashboard button)

Designed to be gentle on live POS servers: READ UNCOMMITTED + NOLOCK, 5 s lock timeout,
only 4 branches at a time by default, one small query per branch for counts.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fdms_core as core  # noqa: E402


def load_config(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8-sig")
    if raw.lstrip().startswith("<?php"):                 # PHP guard line in front of the JSON
        raw = raw.split("?>", 1)[1]
    cfg = json.loads(raw)
    cfg.setdefault("mysql", {})
    cfg.setdefault("sql", {})
    cfg.setdefault("dashboard", {})
    return cfg


def my_connect(cfg):
    import pymysql
    m = cfg["mysql"]
    return pymysql.connect(host=m.get("host", "127.0.0.1"), port=int(m.get("port", 3306)), user=m.get("user", "root"),
                           password=m.get("password", ""), database=m.get("database", "fdms_dashboard"),
                           charset="utf8mb4", autocommit=True)


def init_schema(cfg):
    import pymysql
    m = cfg["mysql"]
    c = pymysql.connect(host=m.get("host", "127.0.0.1"), port=int(m.get("port", 3306)), user=m.get("user", "root"),
                        password=m.get("password", ""), charset="utf8mb4", autocommit=True)
    cur = c.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{m.get('database', 'fdms_dashboard')}` CHARACTER SET utf8mb4")
    cur.execute(f"USE `{m.get('database', 'fdms_dashboard')}`")
    sql = (HERE.parent / "schema.sql").read_text(encoding="utf-8")
    for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
        cur.execute("\n".join(ln for ln in stmt.splitlines() if not ln.strip().startswith("--")))
    # upgrade databases created by older versions (CREATE TABLE IF NOT EXISTS will not add columns)
    migrate_schema(cur)
    c.close()


def migrate_schema(cur):
    """Add columns introduced after 4.0.0 to an existing dashboard database."""
    wanted = [
        ("branches", "current_recon_mode", "VARCHAR(80) NULL"),
        ("branches", "current_recon_state", "VARCHAR(20) NULL"),
        ("fiscal_days", "recon_mode", "VARCHAR(80) NULL"),
        ("fiscal_days", "recon_state", "VARCHAR(20) NULL"),
    ]
    for table, col, ddl in wanted:
        cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, col))
        if not cur.fetchone()[0]:
            cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{col}` {ddl}")


def make_settings(cfg) -> core.Settings:
    st = core.Settings(Path("/nonexistent/none.json"))
    st.update(sql_user=cfg["sql"].get("user", ""), sql_password=cfg["sql"].get("password", ""),
              status_map=cfg.get("status_map", {}), recon_map=cfg.get("recon_map", {}),
              columns=cfg.get("columns", {}),
              query_timeout=int(cfg["dashboard"].get("query_timeout", 30)),
              search_depth=int(cfg["dashboard"].get("search_depth", 2000)))
    return st


def now():
    return dt.datetime.now().replace(microsecond=0)


# --------------------------------------------------------------------------
def pull_branch(name, bcfg, st, keep_days, known_failed):
    """Runs in a worker thread; touches only the branch SQL server. Returns a plain dict."""
    t0 = time.time()
    sess = core.BranchSession(name, bcfg, st)
    try:
        days = sess.fiscal_days()
        if not days:
            raise core.BranchError("Fiscal Day Entry table is empty.")
        failed = [d for d in days if d.state == core.FAILED]
        keep = {d.day_no: d for d in days[:keep_days]}
        for d in failed:
            keep[d.day_no] = d
        by_no = {d.day_no: d for d in days}
        for fn in known_failed:                       # previously failed days: refresh so fixed ones clear
            if fn in by_no:
                keep[fn] = by_no[fn]
        counts = sess.invoice_counts(sorted(keep))
        for no, d in keep.items():
            d.invoices, d.fiscalised = counts.get(no, (0, 0))
        return {"ok": True, "days": list(keep.values()), "current": days[0], "failed": failed,
                "unmapped": sorted(sess.unmapped_raw), "ms": int((time.time() - t0) * 1000)}
    except Exception as e:  # noqa: BLE001
        msg = str(e) if isinstance(e, core.BranchError) else sess.safe(e)
        return {"ok": False, "error": msg[:900], "ms": int((time.time() - t0) * 1000)}
    finally:
        sess.close()


def save_result(db, name, res):
    cur = db.cursor()
    ts = now()
    if not res["ok"]:
        cur.execute("INSERT INTO branches (branch,last_pull_at,last_error,last_ms) VALUES (%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE last_pull_at=VALUES(last_pull_at), last_error=VALUES(last_error), last_ms=VALUES(last_ms)",
                    (name, ts, res["error"], res["ms"]))
        return
    rows = [(name, d.day_no, d.seq, d.state, d.raw_status[:80], d.recon_mode[:80], d.recon,
             d.opened, d.closed, d.invoices, d.fiscalised, ts) for d in res["days"]]
    cur.executemany(
        "INSERT INTO fiscal_days (branch,day_no,day_seq,state,raw_status,recon_mode,recon_state,opened_at,closed_at,invoices,fiscalised,pulled_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE day_seq=VALUES(day_seq), state=VALUES(state), "
        "raw_status=VALUES(raw_status), recon_mode=VALUES(recon_mode), recon_state=VALUES(recon_state), "
        "opened_at=VALUES(opened_at), closed_at=VALUES(closed_at), "
        "invoices=VALUES(invoices), fiscalised=VALUES(fiscalised), pulled_at=VALUES(pulled_at)", rows)
    c, failed = res["current"], res["failed"]
    oldest = min(failed, key=lambda d: d.seq).day_no if failed else None
    note = None
    if res["unmapped"] and c.state == core.UNKNOWN:
        note = "Status values not recognised: " + ", ".join(res["unmapped"]) + " - add them to status_map in config.php"
    cur.execute(
        "INSERT INTO branches (branch,current_day,current_day_seq,current_state,current_raw,current_recon_mode,current_recon_state,"
        "opened_at,closed_at,invoices_current,"
        "failed_days,oldest_failed_day,last_pull_at,last_ok_at,last_error,last_ms) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE current_day=VALUES(current_day), current_day_seq=VALUES(current_day_seq), current_state=VALUES(current_state), "
        "current_raw=VALUES(current_raw), current_recon_mode=VALUES(current_recon_mode), current_recon_state=VALUES(current_recon_state), "
        "opened_at=VALUES(opened_at), closed_at=VALUES(closed_at), invoices_current=VALUES(invoices_current), "
        "failed_days=VALUES(failed_days), oldest_failed_day=VALUES(oldest_failed_day), last_pull_at=VALUES(last_pull_at), "
        "last_ok_at=VALUES(last_ok_at), last_error=VALUES(last_error), last_ms=VALUES(last_ms)",
        (name, c.day_no, c.seq, c.state, c.raw_status[:80], c.recon_mode[:80], c.recon,
         c.opened, c.closed, c.invoices, len(failed), oldest, ts, ts, note, res["ms"]))


# --------------------------------------------------------------------------
def run(cfg, names, run_id, trigger):
    branches = core.load_branches(HERE / "branches.json")
    names = [n for n in names if n in branches]
    st = make_settings(cfg)
    dash = cfg["dashboard"]
    keep_days = int(dash.get("days", 30))
    workers = max(1, min(8, int(dash.get("workers", 4))))
    db = my_connect(cfg)
    cur = db.cursor()
    migrate_schema(cur)                     # safe no-op on an up-to-date database
    scope = "all" if len(names) == len(branches) else ",".join(names)[:250]
    if run_id:
        cur.execute("UPDATE pull_runs SET status='running', total=%s, heartbeat_at=%s WHERE id=%s", (len(names), now(), run_id))
    else:
        cur.execute("INSERT INTO pull_runs (started_at,heartbeat_at,status,scope,total,trigger_by) VALUES (%s,%s,'running',%s,%s,%s)",
                    (now(), now(), scope, len(names), trigger))
        run_id = cur.lastrowid

    cancel = threading.Event()
    stop_watch = threading.Event()

    def watcher():
        w = my_connect(cfg)
        wc = w.cursor()
        while not stop_watch.wait(2):
            wc.execute("SELECT status FROM pull_runs WHERE id=%s", (run_id,))
            r = wc.fetchone()
            if r and r[0] == "cancelling":
                cancel.set()
        w.close()
    threading.Thread(target=watcher, daemon=True).start()

    failed_map = {}
    cur.execute("SELECT branch, day_no FROM fiscal_days WHERE state='FAILED'")
    for b, d in cur.fetchall():
        failed_map.setdefault(b, []).append(d)

    done = ok = bad = 0

    def job(n):
        if cancel.is_set():
            return n, None
        return n, pull_branch(n, branches[n], st, keep_days, failed_map.get(n, []))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for f in as_completed([ex.submit(job, n) for n in names]):
            n, res = f.result()
            if res is None:
                continue
            save_result(db, n, res)
            done += 1
            ok += res["ok"]
            bad += (not res["ok"])
            cur.execute("INSERT INTO pull_log (run_id,branch,ok,message,ms,at) VALUES (%s,%s,%s,%s,%s,%s)",
                        (run_id, n, int(res["ok"]), None if res["ok"] else res["error"], res["ms"], now()))
            cur.execute("UPDATE pull_runs SET done=%s, ok=%s, failed=%s, heartbeat_at=%s WHERE id=%s", (done, ok, bad, now(), run_id))
            print(f"[{done}/{len(names)}] {n}: {'ok' if res['ok'] else 'ERROR ' + res['error'][:120]}", flush=True)
    stop_watch.set()
    final = "cancelled" if cancel.is_set() else ("done" if ok or not names else "failed")
    cur.execute("UPDATE pull_runs SET status=%s, finished_at=%s, done=%s, ok=%s, failed=%s WHERE id=%s", (final, now(), done, ok, bad, run_id))
    cur.execute("DELETE FROM pull_log WHERE at < %s", (now() - dt.timedelta(days=30),))
    cur.execute("DELETE FROM pull_runs WHERE started_at < %s", (now() - dt.timedelta(days=90),))
    db.close()
    return 0 if final in ("done", "cancelled") else 1


def check(cfg):
    out = {"python": sys.version.split()[0], "branches": len(core.load_branches(HERE / "branches.json"))}
    try:
        import pyodbc
        out["odbc_drivers"] = pyodbc.drivers()
        out["odbc_selected"] = core.pick_driver()
    except Exception as e:  # noqa: BLE001
        out["odbc_error"] = str(e)
    try:
        my_connect(cfg).close()
        out["mysql"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["mysql"] = f"error: {e}"
    out["sql_login_set"] = bool(cfg["sql"].get("user") and cfg["sql"].get("password"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE.parent / "config.php"))
    ap.add_argument("--run-id", type=int)
    ap.add_argument("--branches")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--trigger", default="cli")
    a = ap.parse_args()
    cfg = load_config(Path(a.config))
    if a.check:
        print(json.dumps(check(cfg)))
        return 0
    if a.init:
        init_schema(cfg)
        print("schema ok")
        return 0
    all_names = sorted(core.load_branches(HERE / "branches.json"))
    names = [n.strip() for n in a.branches.split(",")] if a.branches else all_names
    try:
        return run(cfg, names, a.run_id, a.trigger)
    except Exception as e:  # noqa: BLE001
        if a.run_id:
            try:
                db = my_connect(cfg)
                db.cursor().execute("UPDATE pull_runs SET status='failed', finished_at=%s WHERE id=%s", (now(), a.run_id))
            except Exception:  # noqa: BLE001
                pass
        print("FATAL:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
