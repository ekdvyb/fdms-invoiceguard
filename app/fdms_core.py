"""
FDMS InvoiceGuard - shared core (used by the desktop app and the CLI)

Developer: ZEROBUG INC

Responsibilities
  * branch directory (IP / database / tables)           -> load_branches()
  * per-user + machine settings                          -> Settings
  * read-only, non-blocking SQL access to a branch       -> BranchSession
  * Fiscal Day Entry discovery + status classification   -> classify_status(), FiscalDay
  * "which day do I need to scan?" decision              -> decide_target()
  * ZIMRA receipt verification                           -> verify_receipt()
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

APP_NAME = "FDMS InvoiceGuard"
APP_VERSION = "v4.9"
DEVELOPER = "ZEROBUG INC"
SLUG = "fdms-invoiceguard"

# --------------------------------------------------------------------------
#  Paths
# --------------------------------------------------------------------------
def _frozen_dir() -> Optional[Path]:
    return Path(sys._MEIPASS) if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS") else None


def resource_path(name: str) -> Path:
    """Find a bundled resource (PyInstaller, installed package, or source tree)."""
    here = Path(__file__).resolve().parent
    candidates = [
        (_frozen_dir() or here) / name,
        here / name,
        here / "assets" / name,
        Path(f"/usr/share/{SLUG}") / name,
        Path(f"/usr/share/{SLUG}/assets") / name,
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[1]


def user_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "FDMS_InvoiceGuard"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / SLUG


def machine_config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "FDMS_InvoiceGuard"
    return Path("/etc") / SLUG


def default_report_dir() -> Path:
    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("USERPROFILE", home)) / "Desktop"
    else:
        base = home / "Documents"
    return (base if base.exists() else home) / "FDMS_Reports"


# --------------------------------------------------------------------------
#  Settings
# --------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "sql_user": "",
    "sql_password": "",
    "report_dir": "",
    "workers": 25,            # parallel ZIMRA URL checks
    "query_timeout": 30,      # seconds per SQL statement
    "history_days": 5,        # fiscal days shown in the timeline
    "search_depth": 2000,     # fiscal-day-entry rows scanned when hunting for a failed day
    "auto_scan": False,       # start scanning immediately after the day is detected
    "zimra_down_since": 0.0,  # epoch seconds of the last ZIMRA ONLINE -> OFFLINE transition
    "last_branch": "",
    "status_map": {},         # raw status value (str) -> OPEN|CLOSING|CLOSED|FAILED  (for numeric option fields)
    "recon_map": {},          # raw reconciliation mode -> AUTO|MANUAL|AUTO_FAILED  (for numeric option fields)
    "columns": {},            # optional overrides: {"status": "Fiscal Day Status", "day_no": "...", ...}
}


class Settings(dict):
    """dict with load/save. Machine-wide file gives defaults, per-user file overrides."""

    def __init__(self, path: Optional[Path] = None):
        super().__init__(DEFAULT_SETTINGS)
        self.user_path = Path(path) if path else user_config_dir() / "settings.json"
        layers = [machine_config_dir() / "settings.json"]
        if getattr(sys, "frozen", False):
            layers.append(Path(sys.executable).parent / "settings.json")
        layers.append(self.user_path)
        for p in layers:
            try:
                self.update(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        # Ignore credentials left behind by older builds: SQL authentication
        # must be entered again for every branch switch.
        self["sql_user"] = ""
        self["sql_password"] = ""

    def save(self) -> None:
        self.user_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.user_path.with_suffix(".tmp")
        # SQL credentials live only for the current connection. Strip them on
        # every save path so no dialog can accidentally persist a password.
        data = {k: v for k, v in self.items() if k not in ("sql_user", "sql_password")}
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.user_path)

    @property
    def configured(self) -> bool:
        return bool(self["sql_user"] and self["sql_password"])


def load_branches(path: Optional[Path] = None) -> dict:
    """branches.json: user override > machine > bundled."""
    for p in ([Path(path)] if path else [user_config_dir() / "branches.json",
                                         machine_config_dir() / "branches.json",
                                         resource_path("branches.json")]):
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            if data:
                return data
        except (OSError, ValueError):
            continue
    raise FileNotFoundError("branches.json not found")


def company_table_name(cfg: dict) -> str:
    """The branch's '$Company Information' table (config override, else fiscal prefix)."""
    if cfg.get("company_table"):
        return cfg["company_table"]
    return cfg["fiscal_table"].rsplit("$", 1)[0] + "$Company Information"


def customer_table_name(cfg: dict) -> str:
    """The branch's '$Customer' table (config override, else the company-table prefix)."""
    if cfg.get("customer_table"):
        return cfg["customer_table"]
    base = cfg.get("company_table") or cfg.get("posted_table") or cfg["fiscal_table"]
    return str(base).rsplit("$", 1)[0] + "$Customer"


def customer_table_alternates(cfg: dict) -> list[str]:
    configured = cfg.get("customer_table_alts")
    if configured is not None:
        return list(dict.fromkeys(configured))
    related = (list(cfg.get("company_table_alts", []))
               + list(cfg.get("posted_table_alts", []))
               + list(cfg.get("fiscal_table_alts", [])))
    return list(dict.fromkeys(name.rsplit("$", 1)[0] + "$Customer" for name in related))


# --------------------------------------------------------------------------
#  Fiscal day model + status classification
# --------------------------------------------------------------------------
OPEN, CLOSING, CLOSED, FAILED, UNKNOWN = "OPEN", "CLOSING", "CLOSED", "FAILED", "UNKNOWN"
STATE_LABEL = {OPEN: "Open", CLOSING: "Closing", CLOSED: "Closed", FAILED: "Close failed", UNKNOWN: "Unknown"}

# Reconciliation Mode tells us how the fiscal day was closed: automatically or manually.
# AUTO_FAILED means the table explicitly says an automatic close failed.
RECON_AUTO, RECON_MANUAL, RECON_AUTO_FAILED, RECON_UNKNOWN = "AUTO", "MANUAL", "AUTO_FAILED", "UNKNOWN"
RECON_LABEL = {RECON_AUTO: "Auto", RECON_MANUAL: "Manual", RECON_AUTO_FAILED: "Auto close failed",
               RECON_UNKNOWN: "Unknown"}
RECON_VALUES = (RECON_AUTO, RECON_MANUAL, RECON_AUTO_FAILED)


def classify_recon(raw, recon_map: Optional[dict] = None) -> str:
    """Turn the Fiscal Day Entry 'Reconciliation Mode' value into AUTO / MANUAL / AUTO_FAILED.

    ZIMRA's FDMS defines reconciliationMode as "automatically or manually".  Handles text such
    as 'Automatic', 'Auto close', 'Manual', 'Auto close failed', plus numeric option values via
    recon_map (e.g. {"0": "MANUAL", "1": "AUTO"}).
    """
    if raw is None:
        return RECON_UNKNOWN
    key = str(raw).strip()
    if recon_map and key in recon_map:
        v = str(recon_map[key]).upper()
        if v in RECON_VALUES:
            return v
    norm = re.sub(r"[^a-z]", "", key.lower())
    if not norm:
        return RECON_UNKNOWN          # purely numeric / empty -> needs recon_map
    failed = "fail" in norm or "error" in norm or "reject" in norm
    if failed:
        return RECON_MANUAL if "manual" in norm else RECON_AUTO_FAILED
    if "manual" in norm or norm == "m":
        return RECON_MANUAL
    if "auto" in norm or norm == "a":
        return RECON_AUTO
    return RECON_UNKNOWN


def classify_status(raw, status_map: Optional[dict] = None) -> str:
    """Turn whatever the Fiscal Day Status column holds into one of the five states.

    Handles ZIMRA wording (FiscalDayOpened / FiscalDayCloseInitiated / FiscalDayCloseFailed /
    FiscalDayClosed), loose text ('Close Day Failed'), and numeric option values via status_map.
    """
    if raw is None:
        return UNKNOWN
    key = str(raw).strip()
    if status_map and key in status_map:
        v = str(status_map[key]).upper()
        if v in (OPEN, CLOSING, CLOSED, FAILED):
            return v
    norm = re.sub(r"[^a-z]", "", key.lower())
    if not norm:
        return UNKNOWN          # purely numeric / empty -> needs status_map
    if "fail" in norm or "error" in norm or "reject" in norm:
        return FAILED
    if "initiat" in norm or "closing" in norm or "pending" in norm or "progress" in norm:
        return CLOSING
    if "clos" in norm:
        return CLOSED
    if "open" in norm:
        return OPEN
    return UNKNOWN


@dataclass
class FiscalDay:
    day_no: str
    state: str = UNKNOWN
    raw_status: str = ""
    opened: Optional[dt.datetime] = None
    closed: Optional[dt.datetime] = None
    entry_no: int = 0
    invoices: Optional[int] = None       # posted documents on that fiscal day
    fiscalised: Optional[int] = None     # ... of which carry a QR code
    recon_mode: str = ""                 # raw value of the Reconciliation Mode column
    recon: str = RECON_UNKNOWN           # AUTO | MANUAL | AUTO_FAILED | UNKNOWN

    @property
    def seq(self) -> int:
        try:
            return int(str(self.day_no).strip())
        except ValueError:
            return 0

    @property
    def label(self) -> str:
        return STATE_LABEL.get(self.state, self.state)

    @property
    def recon_label(self) -> str:
        """Short human label for the reconciliation mode (raw value if it cannot be classified)."""
        if self.recon == RECON_UNKNOWN:
            return self.recon_mode or RECON_LABEL[RECON_UNKNOWN]
        if self.recon == RECON_AUTO and self.state == FAILED:
            return "Auto · failed"
        if self.recon == RECON_MANUAL and self.state == FAILED:
            return "Manual · failed"
        return RECON_LABEL.get(self.recon, self.recon)


@dataclass
class Decision:
    target: Optional[FiscalDay]
    current: Optional[FiscalDay]
    reason: str
    found_in_recent: bool = True        # False -> target came from the wider search
    level: str = "ok"                   # ok | warn | none


def decide_target(days: list[FiscalDay], recent_n: int = 5) -> Decision:
    """days: newest first, one entry per fiscal day.

    * current day OPEN/CLOSING -> look back for the most recent day whose close failed
    * current day CLOSED       -> most recent close-failed day (search the whole history)
    * current day FAILED       -> that day
    """
    if not days:
        return Decision(None, None, "No fiscal days were found in the Fiscal Day Entry table.", level="none")
    cur = days[0]
    failed = next((d for d in days if d.state == FAILED), None)
    in_recent = failed is not None and days.index(failed) < recent_n

    if cur.state == FAILED:
        return Decision(cur, cur, f"Fiscal day {cur.day_no} (the latest) failed to close - selected for verification. "
                                  "Press SCAN when you are ready.")
    if cur.state in (OPEN, CLOSING):
        head = f"Fiscal day {cur.day_no} is still {STATE_LABEL[cur.state].lower()}"
        if failed:
            where = "" if in_recent else " (older than the last %d days)" % recent_n
            return Decision(failed, cur, f"{head}. The last close-failed day is {failed.day_no}{where} - "
                                         "selected for verification. Press SCAN when you are ready.",
                            found_in_recent=in_recent)
        return Decision(None, cur, f"{head}, and no close-failed day exists in the history searched.", level="none")
    # CLOSED / UNKNOWN
    if failed:
        where = "" if in_recent else " (older than the last %d days)" % recent_n
        return Decision(failed, cur, f"Latest day {cur.day_no} is {STATE_LABEL[cur.state].lower()}. "
                        f"Most recent close-failed day is {failed.day_no}{where} - selected for verification. "
                        f"Press SCAN when you are ready.", found_in_recent=in_recent)
    unk = " Status values were not recognised - check Settings > Status mapping." if cur.state == UNKNOWN else ""
    return Decision(None, cur, f"No close-failed day found in the history searched.{unk}", level="none")


# --------------------------------------------------------------------------
#  SQL access (read-only, never blocks the branch's POS)
# --------------------------------------------------------------------------
def q(ident: str) -> str:
    return "[" + str(ident).replace("]", "]]") + "]"


def _column_name_key(name: str) -> str:
    return re.sub(r"[\s_]+", " ", str(name)).strip().casefold()


def _find_column(cols: list[str], aliases: tuple[str, ...]) -> Optional[str]:
    by_key = {_column_name_key(c): c for c in cols}
    return next((by_key[_column_name_key(alias)] for alias in aliases
                 if _column_name_key(alias) in by_key), None)


ZIMRA_EXPORT_COLUMNS = ("FDMS Exported to Zimra", "FDMS Eported to Zimra")
CUSTOMER_FIELD_ALIASES = {
    "No_": ("No_", "Customer No_"),
    "Name": ("Name",),
    "Phone Number": ("Phone No_", "Phone Number", "Phone"),
    "E-Mail": ("E-Mail", "Email", "E-Mail Address"),
    "Currency Code": ("Currency Code",),
    "VAT Registration No_": ("VAT Registration No_",),
    "Taxpayer Identification No_": ("Taxpayer Identification No_",),
    "Exempt LE KYC Documents": ("Exempt LE KYC Documents",),
}
INVOICE_REPORT_FIELDS = (
    "Client Code", "Invoice Number",
    "No_", "Name", "Phone Number", "E-Mail", "Currency Code",
    "Total Amount", "VAT Registration No_", "Taxpayer Identification No_",
)


def kyc_exemption_label(value) -> str:
    value = "" if value is None else str(value).strip().casefold()
    if value in ("1", "true", "yes", "y"):
        return "Exempt"
    if value in ("0", "false", "no", "n"):
        return "Not exempt"
    return "Unknown"


def customer_number_key(value) -> str:
    return "" if value is None else str(value).strip().casefold()


def offline_flag(value) -> bool:
    """Interpret a value from the Company Information 'offline' column."""
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ("1", "true", "yes", "y", "offline")


ODBC_PREFERENCE = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
                   "ODBC Driver 13 for SQL Server", "SQL Server Native Client 11.0", "SQL Server")

# OpenSSL 3 / SChannel wording for a TLS version or cipher mismatch.
_TLS_MARKERS = ("unsupported protocol", "ssl provider", "ssl routines", "ssl_connect",
                "wrong version number", "unknown protocol", "tls", "certificate verify failed")


def is_tls_error(err) -> bool:
    s = str(err).lower()
    return any(m in s for m in _TLS_MARKERS)


def is_db_access_error(err) -> bool:
    """SQL Server 4060 / 911: the login cannot open the named database."""
    s = str(err).lower()
    return ("4060" in s or "cannot open database" in s
            or ("does not exist" in s and "database" in s))


def pick_driver(prefer: str | None = None) -> str:
    import pyodbc
    have = pyodbc.drivers()
    for pref in ([prefer] if prefer else []) + list(ODBC_PREFERENCE):
        if pref and pref in have:
            return pref
    for d in have:
        if "sql server" in d.lower():
            return d
    raise RuntimeError(
        "No SQL Server ODBC driver found. Install 'ODBC Driver 18 for SQL Server' "
        "(Windows: Microsoft download; Linux: msodbcsql18 from packages.microsoft.com).")


class BranchError(Exception):
    pass


_COL_RULES = {
    # key: ordered regexes, first column matching the earliest rule wins
    "day_no": [r"^fiscal day no_?$", r"fiscal\s*day\s*no", r"^day\s*no", r"fiscal.*day.*(no|number|id)"],
    "status": [r"^fiscal day status$", r"fiscal\s*day\s*status", r"day\s*status", r"status"],
    "entry_no": [r"^entry no_?$", r"^entry\s*no", r"^line no_?$"],
    "recon": [r"^reconciliation mode$", r"reconcil\w*\s*mode", r"^recon\w*\s*mode",
              r"^reconciliation$", r"reconcil\w*", r"auto\w*\s*close", r"close\w*\s*mode"],
}


def _first(cols, patterns, exclude=()):
    for pat in patterns:
        for c in cols:
            if c in exclude:
                continue
            if re.search(pat, c, re.I):
                return c
    return None


def map_columns(cols: list[str], overrides: Optional[dict] = None) -> dict:
    """Work out which physical columns hold day no, status, entry no, reconciliation mode and open/close times."""
    overrides = overrides or {}
    by_lower = {c.lower(): c for c in cols}
    m = {}
    for key in ("day_no", "status", "entry_no", "recon"):
        ov = overrides.get(key)
        m[key] = by_lower.get(str(ov).lower()) if ov else None
        if not m[key]:
            m[key] = _first(cols, _COL_RULES[key], exclude={v for v in m.values() if v})
    used = {v for v in m.values() if v}
    for which, kw in (("opened", "open"), ("closed", "clos")):
        ov = overrides.get(which)
        if ov and ov.lower() in by_lower:
            m[which] = [by_lower[ov.lower()]]
            continue
        cand = [c for c in cols if re.search(kw, c, re.I) and c not in used and not re.search(r"status|no_?$", c, re.I)]
        dates = [c for c in cand if re.search("date", c, re.I)]
        times = [c for c in cand if re.search("time", c, re.I) and c not in dates]
        other = [c for c in cand if c not in dates and c not in times]
        m[which] = (dates[:1] + times[:1]) or other[:1]
        if not m[which]:
            m[which] = []
    return m


def _as_dt(v) -> Optional[dt.datetime]:
    if isinstance(v, dt.datetime):
        return v if v.year > 1900 else None
    if isinstance(v, dt.date):
        return dt.datetime(v.year, v.month, v.day) if v.year > 1900 else None
    return None


def _combine(values: list) -> Optional[dt.datetime]:
    """[date] | [datetime] | [date, time]  ->  datetime (NAV stores times as 1754-01-01 hh:mm)."""
    if not values:
        return None
    first = _as_dt(values[0])
    if len(values) > 1:
        t = values[1]
        tt = t.time() if isinstance(t, dt.datetime) else (t if isinstance(t, dt.time) else None)
        if first and tt:
            return dt.datetime.combine(first.date(), tt)
        if first is None and tt is None:
            return None
    return first


def _clean_err(err: Exception, secrets: tuple) -> str:
    s = str(err)
    for sec in secrets:
        if sec:
            s = s.replace(sec, "********")
    return s


class BranchSession:
    """One branch. Connect lazily, resolve the right fiscal table, read days & invoice counts."""

    def __init__(self, name: str, cfg: dict, settings: Settings, log: Callable[[str, str], None] = lambda m, t="info": None):
        self.name, self.cfg, self.settings, self.log = name, dict(cfg), settings, log
        self.conn = None
        self.fiscal_table = cfg["fiscal_table"]
        self.posted_table = cfg["posted_table"]
        self.posted_table_alts = [t for t in cfg.get("posted_table_alts", []) if t != self.posted_table]
        self.company_table = company_table_name(cfg)
        self.customer_table = customer_table_name(cfg)
        self.customer_table_alts = customer_table_alternates(cfg)
        self.db = cfg["db"]
        self.cols: dict = {}
        self.customer_columns: dict[str, Optional[str]] = {}
        self.col_names: list[str] = []
        self.unmapped_raw: set[str] = set()
        self._offline_col: Optional[str] = None
        self._posted_resolved = False

    # -- connection -------------------------------------------------------
    def _conn_str(self, db: str, drv: str | None = None) -> str:
        drv = drv or pick_driver(self.cfg.get("odbc_driver"))
        pwd = str(self.settings["sql_password"]).replace("}", "}}")
        s = (f"DRIVER={{{drv}}};SERVER={self.cfg['ip']};DATABASE={db};"
             f"UID={self.settings['sql_user']};PWD={{{pwd}}};")
        if "ODBC Driver" in drv:
            s += "Encrypt=no;TrustServerCertificate=yes;"
        return s

    def _driver_candidates(self) -> list[str]:
        """Preferred driver first; older installed drivers as TLS fallbacks."""
        import pyodbc
        prefer = self.cfg.get("odbc_driver")
        if prefer:
            return [pick_driver(prefer)]
        have = set(pyodbc.drivers())
        primary = pick_driver()
        ordered = [primary]
        ordered += [p for p in ODBC_PREFERENCE if p in have and p != primary]
        ordered += [d for d in have if "sql server" in d.lower() and d not in ordered]
        return ordered

    def connect(self):
        import pyodbc
        if self.conn is not None:
            return self.conn
        last = None
        drivers = self._driver_candidates()
        for db in [self.cfg["db"]] + list(self.cfg.get("db_alts", [])):
            for i, drv in enumerate(drivers):
                try:
                    c = pyodbc.connect(self._conn_str(db, drv), timeout=15, autocommit=True)
                    c.timeout = int(self.settings["query_timeout"])
                    cur = c.cursor()
                    # never take or wait on locks in the branch's live POS database
                    cur.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; SET LOCK_TIMEOUT 5000;")
                    self.conn, self.db = c, db
                    if db != self.cfg["db"]:
                        self.log(f"Database '{self.cfg['db']}' not found - using '{db}'.", "warn")
                    if drv != drivers[0]:
                        self.log(f"Connected with '{drv}': '{drivers[0]}' could not negotiate TLS "
                                 "with this server.", "warn")
                    if not self._posted_resolved:
                        self._posted_resolved = True
                        try:
                            self.resolve_posted_table()
                        except Exception as e:  # noqa: BLE001 - never break the session over name probing
                            self.log(f"Posted table probe failed: {self.safe(e)}", "warn")
                    return c
                except Exception as e:  # noqa: BLE001
                    last = e
                    # A TLS handshake failure is worth retrying with an older
                    # driver (18 requires TLS 1.2; some branches run older SQL).
                    if is_tls_error(e) and i + 1 < len(drivers):
                        continue
                    break
        raise BranchError(self.safe(last))

    def safe(self, err) -> str:
        args = getattr(err, "args", ())
        base = args[1] if len(args) == 2 and isinstance(args[1], str) else err   # pyodbc: (sqlstate, message)
        s = _clean_err(base, (self.settings["sql_password"],))
        s = s.replace(self.cfg["ip"], "[server]")
        if is_tls_error(s):
            s += ("\n\n[TLS guidance] This server could not negotiate TLS with the installed ODBC driver. "
                  "ODBC Driver 18 requires TLS 1.2. Fix the server's TLS settings, install "
                  "'ODBC Driver 17 for SQL Server' (the app will then retry automatically), or set "
                  "\"odbc_driver\" for this branch in branches.json to a driver installed here.")
        if is_db_access_error(s):
            tried = [self.cfg["db"]] + list(self.cfg.get("db_alts", []))
            s += (f"\n\n[Database access] The login could not open the database. Tried: {', '.join(tried)} "
                  "on [server]. Either the database name has changed (send the exact name shown in the "
                  "error to support so a fallback can be added) or this login needs access granted to "
                  "that database by the DBA.")
        return s

    def close(self):
        try:
            if self.conn:
                self.conn.close()
        finally:
            self.conn = None

    # -- fiscal table -----------------------------------------------------
    def _columns_of(self, table: str) -> list[str]:
        cur = self.connect().cursor()
        cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ? ORDER BY ORDINAL_POSITION", table)
        return [r[0] for r in cur.fetchall()]

    def resolve_customer_table(self) -> str:
        if self.customer_columns:
            return self.customer_table
        primary = self.customer_table
        tried = []
        for table in list(dict.fromkeys([primary] + self.customer_table_alts)):
            try:
                cols = self._columns_of(table)
            except Exception as e:  # noqa: BLE001
                tried.append(f"{table} ({self.safe(e).splitlines()[0][:120]})")
                continue
            if not cols:
                tried.append(f"{table} (not found)")
                continue
            mapped = {key: _find_column(cols, aliases)
                      for key, aliases in CUSTOMER_FIELD_ALIASES.items()}
            missing = [key for key in ("No_", "Name") if not mapped[key]]
            if missing:
                tried.append(f"{table} (missing {', '.join(missing)})")
                continue
            self.customer_table = table
            self.customer_columns = mapped
            if table != primary:
                self.log(f"Customer table resolved to alternate name '{table}'.", "warn")
            return table
        raise BranchError("Could not find a usable Customer table. Tried: " + "; ".join(tried))

    def _customer_select_fields(self) -> str:
        fields = []
        for key in CUSTOMER_FIELD_ALIASES:
            col = self.customer_columns.get(key)
            expr = f"CAST({q(col)} AS NVARCHAR(255))" if col else "CAST(NULL AS NVARCHAR(255))"
            fields.append(f"{expr} AS {q(key)}")
        return ", ".join(fields)

    def _customer_record(self, row) -> dict[str, str]:
        record = {
            key: "" if value is None else str(value).strip()
            for key, value in zip(CUSTOMER_FIELD_ALIASES, row)
        }
        for key, col in self.customer_columns.items():
            if not col:
                record[key] = "Column unavailable"
        record["LE KYC Exemption"] = kyc_exemption_label(record["Exempt LE KYC Documents"])
        return record

    def search_customers(self, query: str, limit: int = 100) -> list[dict[str, str]]:
        query = str(query).strip()
        if not query:
            return []
        self.resolve_customer_table()
        limit = max(1, min(int(limit), 500))
        no_col, name_col = self.customer_columns["No_"], self.customer_columns["Name"]
        cur = self.connect().cursor()
        cur.execute(
            f"SELECT TOP {limit} {self._customer_select_fields()} "
            f"FROM {q(self.customer_table)} WITH (NOLOCK) "
            f"WHERE CAST({q(no_col)} AS NVARCHAR(255)) LIKE ? "
            f"OR CAST({q(name_col)} AS NVARCHAR(255)) LIKE ? "
            f"ORDER BY {q(name_col)}, {q(no_col)}",
            f"%{query}%", f"%{query}%",
        )
        return [self._customer_record(row) for row in cur.fetchall()]

    def customers_by_numbers(self, numbers: list[str]) -> dict[str, dict[str, str]]:
        numbers = list(dict.fromkeys(str(n).strip() for n in numbers if n is not None and str(n).strip()))
        if not numbers:
            return {}
        self.resolve_customer_table()
        no_col = self.customer_columns["No_"]
        out = {}
        for i in range(0, len(numbers), 200):
            chunk = numbers[i:i + 200]
            placeholders = ",".join("UPPER(?)" for _ in chunk)
            cur = self.connect().cursor()
            cur.execute(
                f"SELECT {self._customer_select_fields()} FROM {q(self.customer_table)} WITH (NOLOCK) "
                f"WHERE UPPER(LTRIM(RTRIM(CAST({q(no_col)} AS NVARCHAR(255))))) "
                f"IN ({placeholders})",
                *chunk,
            )
            for row in cur.fetchall():
                record = self._customer_record(row)
                out[customer_number_key(record["No_"])] = record
        return out

    def enrich_invoice_customers(self, invoices: list[dict[str, str]]) -> str:
        blank = {key: "" for key in CUSTOMER_FIELD_ALIASES}
        try:
            customers = self.customers_by_numbers(
                [row.get("Sell-to_Buy-from No_", "") for row in invoices])
        except Exception as e:  # noqa: BLE001 - scanning can proceed; the report records the lookup failure
            detail = str(e) if isinstance(e, BranchError) else self.safe(e)
            for invoice in invoices:
                invoice.update(blank)
                invoice["LE KYC Exemption"] = "Unknown"
                invoice["Customer Match"] = "Unavailable"
            return detail

        missing_fields = [key for key, col in self.customer_columns.items() if not col]
        missing_customers = 0
        missing_numbers = 0
        for invoice in invoices:
            customer_number = customer_number_key(invoice.get("Sell-to_Buy-from No_", ""))
            if not customer_number:
                missing_numbers += 1
                invoice.update(blank)
                invoice["LE KYC Exemption"] = "Unknown"
                invoice["Customer Match"] = "Missing Sell-to_Buy-from No_"
                continue
            customer = customers.get(customer_number)
            if customer is None:
                missing_customers += 1
                invoice.update(blank)
                invoice["LE KYC Exemption"] = "Unknown"
                invoice["Customer Match"] = "Not found"
            else:
                invoice.update(customer)
                invoice["Customer Match"] = "Found"
        warnings = []
        if missing_fields:
            warnings.append("Customer table is missing columns: " + ", ".join(missing_fields))
        if missing_numbers:
            warnings.append(f"{missing_numbers} invoice(s) had no Sell-to_Buy-from No_ value")
        if missing_customers:
            warnings.append(f"{missing_customers} sell-to/buy-from number(s) had no matching Customer record")
        return "; ".join(warnings)

    def resolve_posted_table(self) -> str:
        """Use the first configured '$Posted POS Document' table that exists.

        Alternate names from older versions are kept in branches.json, so a
        renamed NAV table does not silently disable QR reads or the
        '[FDMS Exported to Zimra]' submission check.
        """
        existing: list[str] = []
        for table in [self.posted_table] + self.posted_table_alts:
            cols = self._columns_of(table)
            if not cols:
                continue
            existing.append(table)
            # A table carrying the export flag is the active POS table; prefer
            # it over a stale renamed table that may still exist in the DB.
            if _find_column(cols, ZIMRA_EXPORT_COLUMNS):
                break
        chosen = existing[0] if existing else self.posted_table
        if chosen != self.posted_table:
            self.log(f"Posted POS table resolved to alternate name '{chosen}'.", "warn")
        self.posted_table = chosen
        return chosen

    def resolve_fiscal_table(self) -> str:
        """Configured name -> alternates -> any '*$Fiscal Day Entry' table in the DB."""
        tried = [self.fiscal_table] + list(self.cfg.get("fiscal_table_alts", []))
        for t in tried:
            cols = self._columns_of(t)
            if cols:
                if t != self.fiscal_table:
                    self.log(f"Fiscal table resolved to alternate name '{t}'.", "warn")
                self.fiscal_table, self.col_names = t, cols
                return t
        cur = self.connect().cursor()
        cur.execute("SELECT name FROM sys.tables WHERE name LIKE '%$Fiscal Day Entry'")
        found = [r[0] for r in cur.fetchall()]
        if found:
            stem = self.posted_table.split("$")[0].lower()
            found.sort(key=lambda n: (n.split("$")[0].lower() != stem, n))
            self.fiscal_table, self.col_names = found[0], self._columns_of(found[0])
            self.log(f"Fiscal table auto-discovered: '{found[0]}'.", "warn")
            return found[0]
        raise BranchError(f"No '$Fiscal Day Entry' table found in database {self.db}.")

    def prepare(self):
        if not self.col_names:
            self.resolve_fiscal_table()
        self.cols = map_columns(self.col_names, self.settings.get("columns"))
        if not self.cols.get("day_no") or not self.cols.get("status"):
            raise BranchError("Could not find the Fiscal Day No / Fiscal Day Status columns. "
                              "Columns present: " + ", ".join(self.col_names) +
                              ".  Set them in Settings > Column overrides.")

    # -- reads ------------------------------------------------------------
    def fiscal_days(self, depth: Optional[int] = None) -> list[FiscalDay]:
        """One FiscalDay per day, newest first, from the latest `depth` entry rows."""
        self.prepare()
        c = self.cols
        depth = int(depth or self.settings["search_depth"])
        wanted = ([c["day_no"], c["status"]] + ([c["entry_no"]] if c["entry_no"] else [])
                  + ([c["recon"]] if c.get("recon") else []) + c["opened"] + c["closed"])
        order = c["entry_no"] or c["day_no"]
        sql = (f"SELECT TOP {depth} " + ", ".join(q(w) for w in wanted) +
               f" FROM {q(self.fiscal_table)} WITH (NOLOCK) ORDER BY {q(order)} DESC")
        cur = self.connect().cursor()
        cur.execute(sql)
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        smap = self.settings.get("status_map") or {}
        rmap = self.settings.get("recon_map") or {}

        days: dict[str, FiscalDay] = {}
        for r in rows:                                   # newest entry first
            dn = str(r[c["day_no"]]).strip()
            raw = r[c["status"]]
            opened = _combine([r[x] for x in c["opened"]])
            closed = _combine([r[x] for x in c["closed"]])
            raw_recon = r[c["recon"]] if c.get("recon") else None
            recon_txt = "" if raw_recon is None else str(raw_recon).strip()
            recon = classify_recon(raw_recon, rmap)
            d = days.get(dn)
            if d is None:                                # newest entry decides the day's status
                st = classify_status(raw, smap)
                if st == UNKNOWN and raw is not None:
                    self.unmapped_raw.add(str(raw).strip())
                d = days[dn] = FiscalDay(dn, st, "" if raw is None else str(raw).strip(),
                                         opened, closed,
                                         int(r[c["entry_no"]]) if c["entry_no"] and r[c["entry_no"]] is not None else 0,
                                         recon_mode=recon_txt, recon=recon)
            else:                                        # older entries only back-fill missing values
                d.opened = opened or d.opened
                d.closed = d.closed or closed
                if not d.recon_mode and recon_txt:
                    d.recon_mode, d.recon = recon_txt, recon
        out = list(days.values())
        if out and all(d.seq for d in out):
            out.sort(key=lambda d: (d.seq, d.entry_no), reverse=True)
        return out

    def invoice_counts(self, day_nos: list[str]) -> dict[str, tuple[int, int]]:
        """{day_no: (documents, with_qr)} for the given days, one cheap grouped query."""
        if not day_nos:
            return {}
        day = q("FDMS Fiscal Day No_")
        qr = q("FDMS QR Code")
        out: dict[str, tuple[int, int]] = {}
        cur = self.connect().cursor()
        for i in range(0, len(day_nos), 200):
            chunk = [str(x) for x in day_nos[i:i + 200]]
            ph = ",".join("?" * len(chunk))
            cur.execute(
                f"SELECT {day}, COUNT(*), SUM(CASE WHEN {qr} IS NOT NULL AND DATALENGTH({qr}) > 0 THEN 1 ELSE 0 END) "
                f"FROM {q(self.posted_table)} WITH (NOLOCK) WHERE {day} IN ({ph}) GROUP BY {day}", *chunk)
            for r in cur.fetchall():
                out[str(r[0]).strip()] = (int(r[1] or 0), int(r[2] or 0))
        return out

    def qr_invoices(self, day_no: str) -> list[dict[str, str]]:
        """Return receipt URLs and available invoice details from Posted POS Document."""
        cols = self._columns_of(self.posted_table)
        qr_col = _find_column(cols, ("FDMS QR Code",))
        client_col = _find_column(cols, ("Client Code",))
        customer_no_col = _find_column(cols, ("Sell-to_Buy-from No_", "Sell-to Buy-from No_"))
        invoice_no_col = _find_column(
            cols, ("Invoice No_", "Invoice No", "Invoice Number", "Document No_", "Document Number", "No_"))
        total_amount_col = _find_column(
            cols, ("Total Amount Including VAT", "Total Amount", "Amount Including VAT",
                  "Total Including VAT", "Total Incl. VAT", "Amount Incl. VAT", "Gross Amount", "Amount"))
        if not invoice_no_col:
            self.log(f"System invoice-number column not found in '{self.posted_table}'; report values will be blank.",
                     "warn")
        if not total_amount_col:
            self.log(f"Total-amount column not found in '{self.posted_table}'; report values will be blank.", "warn")
        if not qr_col:
            raise BranchError(f"Could not find the FDMS QR Code column in '{self.posted_table}'.")
        if not client_col:
            raise BranchError(f"Could not find the Client Code column in '{self.posted_table}'. "
                              "Client codes are required to identify invalid invoices.")
        customer_no_expr = (
            f"CAST({q(customer_no_col)} AS NVARCHAR(MAX))"
            if customer_no_col else "CAST(NULL AS NVARCHAR(MAX))"
        )
        invoice_no_expr = (
            f"CAST({q(invoice_no_col)} AS NVARCHAR(MAX))"
            if invoice_no_col else "CAST(NULL AS NVARCHAR(MAX))"
        )
        total_amount_expr = q(total_amount_col) if total_amount_col else "NULL"
        sql = (
            f"SELECT CAST({q(qr_col)} AS NVARCHAR(MAX)), CAST({q(client_col)} AS NVARCHAR(MAX)), "
            f"{customer_no_expr}, {invoice_no_expr}, {total_amount_expr} "
            f"FROM {q(self.posted_table)} WITH (NOLOCK) "
            f"WHERE {q('FDMS Fiscal Day No_')} = ? AND {q(qr_col)} IS NOT NULL "
            f"AND DATALENGTH({q(qr_col)}) > 0"
        )
        cur = self.connect().cursor()
        try:
            cur.execute(sql, str(day_no))
        except Exception:
            try:
                cur.execute(
                    sql.replace(f"DATALENGTH({q(qr_col)}) > 0", f"LEN({q(qr_col)}) > 0"), str(day_no))
            except Exception as e:
                raise BranchError(f"Could not read receipt URLs and invoice details from "
                                  f"'{self.posted_table}': {self.safe(e)}") from e
        out = []
        for row in cur.fetchall():
            url = str(row[0]).strip() if row[0] else ""
            if url:
                code = "" if row[1] is None else str(row[1]).strip()
                customer_no = "" if row[2] is None else str(row[2]).strip()
                invoice_no = "" if row[3] is None else str(row[3]).strip()
                total_amount = "" if row[4] is None else str(row[4]).strip()
                out.append({
                    "URL": url,
                    "Client Code": code,
                    "Sell-to_Buy-from No_": customer_no,
                    "Invoice Number": invoice_no,
                    "Total Amount": total_amount,
                })
        return out

    def qr_urls(self, day_no: str) -> list[str]:
        return [row["URL"] for row in self.qr_invoices(day_no)]

    def check_zimra_export(self, day_no: str) -> dict:
        """Was this fiscal day submitted to ZIMRA?

        ``ok=False`` means unsubmitted invoices were found. ``checked=False``
        means the export flag could not be read; callers must block the scan.
        """
        day = q("FDMS Fiscal Day No_")
        tried: list[str] = []
        empty: Optional[dict] = None
        for table in list(dict.fromkeys([self.posted_table] + self.posted_table_alts)):
            note = table
            tried.append(note)
            try:
                cols = self._columns_of(table)
            except Exception as e:  # noqa: BLE001
                tried[-1] += f" (columns unavailable: {self.safe(e).splitlines()[0][:120]})"
                continue
            exp_col = _find_column(cols, ZIMRA_EXPORT_COLUMNS)
            if not exp_col:
                tried[-1] += " (no [FDMS Exported to Zimra] or [FDMS Eported to Zimra] column)"
                continue
            try:
                cur = self.connect().cursor()
                cur.execute(
                    f"SELECT COUNT(*), "
                    f"SUM(CASE WHEN UPPER(LTRIM(RTRIM(CAST({q(exp_col)} AS NVARCHAR(10))))) "
                    f"IN ('1','YES','TRUE','Y') THEN 1 ELSE 0 END) "
                    f"FROM {q(table)} WITH (NOLOCK) WHERE {day} = ?", str(day_no))
                row = cur.fetchone()
                if not row:
                    continue
                total = int(row[0] or 0)
                exported = int(row[1] or 0)
                # Anything not positively flagged as exported counts as NOT
                # submitted (NULL, 0, NO, and any unexpected value alike).
                not_exported = total - exported
                result = {"ok": not_exported == 0,
                          "checked": True, "total": total, "exported": exported,
                          "not_exported": not_exported, "table": table, "column": exp_col}
                if total == 0:
                    empty = result          # keep looking in historical tables
                    continue
                if table != self.posted_table:
                    self.log(f"Submission data found in alternate table '{table}'.", "warn")
                    self.posted_table = table   # QR reads must use the same table
                return result
            except Exception as e:  # noqa: BLE001
                tried[-1] += f" (read failed: {self.safe(e).splitlines()[0][:120]})"
        if empty is not None:
            return empty
        detail = "Could not read the ZIMRA export flag ([FDMS Exported to Zimra] or " \
                 "[FDMS Eported to Zimra]): " + "; ".join(tried)
        self.log(detail, "warn")
        return {"ok": False, "checked": False, "error": detail, "tried": tried}

    # -- company information: manual offline marker -----------------------
    def _offline_column(self) -> str:
        if self._offline_col:
            return self._offline_col
        cols = []
        for table in [self.company_table] + list(self.cfg.get("company_table_alts", [])):
            cols = self._columns_of(table)
            if cols:
                if table != self.company_table:
                    self.log(f"Company Information table resolved to alternate name '{table}'.", "warn")
                    self.company_table = table
                break
        if not cols:
            raise BranchError(f"Company Information table '{self.company_table}' was not found in database {self.db}.")
        matches = [c for c in cols if c.strip().lower() == "offline"] or [c for c in cols if "offline" in c.lower()]
        if not matches:
            raise BranchError(f"Column 'offline' not found in '{self.company_table}'. "
                              "Columns present: " + ", ".join(cols))
        self._offline_col = matches[0]
        return self._offline_col

    def company_offline(self) -> bool:
        """True when the branch's Company Information table marks it offline (1)."""
        col = self._offline_column()
        cur = self.connect().cursor()
        cur.execute(f"SELECT TOP 1 {q(col)} FROM {q(self.company_table)} WITH (NOLOCK)")
        row = cur.fetchone()
        return offline_flag(row[0]) if row else False

    def set_company_offline(self, offline: bool) -> bool:
        """Write 1 (offline) or 0 (online) to the offline column. Needs UPDATE permission."""
        col = self._offline_column()
        cur = self.connect().cursor()
        cur.execute(f"UPDATE {q(self.company_table)} SET {q(col)} = ?", 1 if offline else 0)
        return bool(offline)

    # -- one-shot: what the app does when a branch is picked ---------------
    def probe(self, recent_n: Optional[int] = None) -> tuple[list[FiscalDay], Decision]:
        recent_n = int(recent_n or self.settings["history_days"])
        days = self.fiscal_days()
        recent = days[:recent_n]
        decision = decide_target(days, recent_n)
        want = {d.day_no for d in recent}
        if decision.target:
            want.add(decision.target.day_no)
        counts = self.invoice_counts(sorted(want))
        for d in days:
            if d.day_no in counts:
                d.invoices, d.fiscalised = counts[d.day_no]
        return days, decision


# --------------------------------------------------------------------------
#  ZIMRA receipt verification (behaviour carried over from v3.x)
# --------------------------------------------------------------------------
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
ZIMRA_HOST = "fdms.zimra.co.zw"
ZIMRA_PING_URL = f"https://{ZIMRA_HOST}/Receipt/VerifyReceipt?code=__fdms_ping__"


def make_session(pool: int = 30):
    import requests
    s = requests.Session()
    a = requests.adapters.HTTPAdapter(pool_connections=pool, pool_maxsize=pool)
    s.mount("https://", a)
    s.headers.update({"User-Agent": UA})
    return s


def normalise_url(raw: str) -> str:
    u = str(raw).strip()
    if not u.startswith("http"):
        u = ("https://" + u) if u.startswith("fdms.zimra") else ("https://fdms.zimra.co.zw/" + u)
    return u.replace("http://", "https://")


def ping_zimra(session=None, timeout: float = 8.0) -> dict:
    """Is the public ZIMRA verification portal answering?

    Any HTTP response below 500 is 'online' - an unknown ping code returns a
    normal 200 page, which still proves the portal is up.  Returns
    {"online": bool, "detail": str, "checked": epoch seconds}.
    """
    checked = dt.datetime.now().timestamp()
    own = session is None
    s = session or make_session(2)
    try:
        r = s.get(ZIMRA_PING_URL, timeout=timeout, allow_redirects=True)
        code = int(getattr(r, "status_code", 0) or 0)
        if code >= 500:
            return {"online": False, "detail": f"HTTP {code} from {ZIMRA_HOST}", "checked": checked}
        return {"online": True, "detail": f"HTTP {code or 200} from {ZIMRA_HOST}", "checked": checked}
    except Exception as ex:  # noqa: BLE001
        return {"online": False, "detail": str(ex)[:200] or type(ex).__name__, "checked": checked}
    finally:
        if own:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass


def verify_receipt(session, raw_url: str, retries: int = 1, stop=None, pause=None, timeout: int = 10) -> dict:
    """Verify one receipt.

    ``stop`` and ``pause`` are optional threading.Events. ``stop`` cancels the
    check between requests; ``pause`` suspends it between requests. Both are
    keyword-only in practice so the CLI and tests keep using the simple form.
    """
    url = normalise_url(raw_url)
    code = url.rstrip("/").split("/")[-1]
    status, detail, doc_type, valid = "FAIL", "Invalid/Unverified", "INVOICE", False

    def stopped():
        return stop is not None and stop.is_set()

    def wait_while_paused():
        while pause is not None and pause.is_set() and not stopped():
            time.sleep(0.15)

    def cancelled():
        return {"URL": url, "Status": "STOP", "Detail": "Stopped by user", "Type": doc_type, "Valid": False}

    for attempt in range(retries + 1):
        if stopped():
            return cancelled()
        wait_while_paused()
        if stopped():
            return cancelled()
        try:
            r = session.get(f"https://fdms.zimra.co.zw/Receipt/VerifyReceipt?code={code}",
                            timeout=timeout, allow_redirects=True)
            if stopped():
                return cancelled()
            text = r.text
            if "VALID" not in text.upper() and "INVOICE" not in text.upper():
                wait_while_paused()
                if stopped():
                    return cancelled()
                text = session.get(url, timeout=timeout, allow_redirects=True).text
            if stopped():
                return cancelled()
            up = text.upper()
            if "CREDIT NOTE" in up or "DEBIT NOTE" in up:
                doc_type = "NOTE"
            # Classify strictly. "VALID" is a substring of "INVALID", and a
            # "Not Found" page can contain the word "valid" elsewhere, so
            # negative evidence must be checked before any positive match.
            # Word boundaries keep an advisory sentence such as "if this
            # invoice is invalid, contact us" from overturning an explicit
            # "INVOICE IS VALID" result.
            has_valid_word = re.search(r"\bVALID\b", up) is not None
            has_invalid_word = re.search(r"\bINVALID\b", up) is not None
            if "NOT FOUND" in up:
                status, detail = "FAIL", "Not Found"
            elif "NOT VALID" in up or "VALIDATION ERROR" in up:
                status, detail = "FAIL", _scrape_errors(text) or "Validation Error"
            elif "INVOICE IS VALID" in up:
                status, detail, valid = "PASS", "Verified", True
            elif has_invalid_word:
                status, detail = "FAIL", _scrape_errors(text) or "Invalid/Unverified"
            elif has_valid_word:
                status, detail, valid = "PASS", "Verified", True
            break
        except Exception as ex:  # noqa: BLE001
            status, detail = "ERROR", str(ex)[:200]
            if attempt == retries:
                break
    return {"URL": url, "Status": status, "Detail": detail, "Type": doc_type, "Valid": valid}


def _scrape_errors(html: str) -> str:
    try:
        h = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.I | re.S)
        h = re.sub(r"<style[^>]*>.*?</style>", "", h, flags=re.I | re.S)
        lines = [ln.strip() for ln in re.sub(r"<[^>]+>", "\n", h).split("\n") if ln.strip()]
        raw = "\n".join(lines)
        up = raw.upper()
        s = up.find("VALIDATION ERRORS")
        if s == -1:
            return ""
        ends = [e for e in (up.find("REVIEW INVOICE", s), up.find("SUBMIT A COMPLAINT", s)) if e > s]
        if ends:
            return raw[s + len("VALIDATION ERRORS"):min(ends)].strip()
        for i, ln in enumerate(lines):
            if "VALIDATION ERRORS" in ln.upper() and i + 1 < len(lines):
                return lines[i + 1].strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


# --------------------------------------------------------------------------
#  Report
# --------------------------------------------------------------------------
def write_report(path: Path, branch: str, day_no: str, results: list[dict], meta: Optional[dict] = None) -> Path:
    import xlsxwriter
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = xlsxwriter.Workbook(str(path))
    base = {"font_name": "Segoe UI", "font_size": 10}
    hdr = wb.add_format({**base, "bold": True, "bg_color": "#1F2937", "font_color": "#FFFFFF", "border": 0})
    url_f = wb.add_format({**base, "font_color": "#2F81F7", "underline": 1})
    red = wb.add_format({**base, "font_color": "#C0392B", "text_wrap": True, "valign": "top"})
    grn = wb.add_format({**base, "font_color": "#1E8449"})
    amb = wb.add_format({**base, "font_color": "#B9770E", "text_wrap": True})
    bold = wb.add_format({**base, "bold": True})
    plain = wb.add_format(base)
    amount_fmt = wb.add_format({**base, "num_format": "#,##0.00"})

    inv = [r for r in results if r["Type"] == "INVOICE"]
    bad = [r for r in inv if r["Status"] != "PASS"]
    ok = [r for r in inv if r["Status"] == "PASS"]
    notes = [r for r in results if r["Type"] == "NOTE"]

    s = wb.add_worksheet("SUMMARY"); s.set_tab_color("#2F81F7"); s.set_column("A:A", 26); s.set_column("B:B", 48)
    rows = [("Branch", branch), ("Fiscal day", day_no), ("Generated", dt.datetime.now().strftime("%Y-%m-%d %H:%M")),
            ("Documents checked", len(results)), ("Invoices valid", len(ok)), ("Invoices INVALID", len(bad)),
            ("Credit/Debit notes", len(notes)), ("App", f"{APP_NAME} {APP_VERSION}")]
    for k, v in (meta or {}).items():
        rows.append((k, v))
    for i, (k, v) in enumerate(rows):
        s.write(i, 0, k, bold); s.write(i, 1, v, plain)

    def sheet(name, color, data, head2, fmt, include_customer_details=False):
        w = wb.add_worksheet(name); w.set_tab_color(color)
        if include_customer_details:
            fields = INVOICE_REPORT_FIELDS
            headers = tuple(
                "CLIENT CODE" if f == "Client Code" else "Customer No_" if f == "No_" else f
                for f in fields
            ) + ("URL", "Status", head2)
            widths = (18, 22, 18, 28, 17, 24, 16, 16, 22, 30, 70, 12, 80)
            for col, width in enumerate(widths):
                w.set_column(col, col, width)
        else:
            w.set_column("A:A", 70); w.set_column("B:B", 12); w.set_column("C:C", 80)
            headers = ("URL", "Status", head2)
        for c, h in enumerate(headers):
            w.write(0, c, h, hdr)
        for i, r in enumerate(data, 1):
            if include_customer_details:
                for col, field in enumerate(fields):
                    value = r.get(field, "")
                    if field == "Total Amount" and value not in ("", None):
                        try:
                            value = float(value)
                        except (TypeError, ValueError):
                            w.write(i, col, value, fmt)
                        else:
                            if math.isfinite(value):
                                w.write_number(i, col, value, amount_fmt)
                            else:
                                w.write(i, col, value, fmt)
                    else:
                        w.write(i, col, value, fmt)
                url_col = len(fields)
                w.write_url(i, url_col, r["URL"], url_f, r["URL"])
                w.write(i, url_col + 1, r["Status"], fmt)
                w.write(i, url_col + 2, r["Detail"], fmt)
            else:
                w.write_url(i, 0, r["URL"], url_f, r["URL"])
                w.write(i, 1, r["Status"], fmt)
                w.write(i, 2, r["Detail"], fmt)
        w.freeze_panes(1, 0)
        if data:
            w.autofilter(0, 0, len(data), len(headers) - 1)

    sheet("INVALID_INVOICES", "#E54D4D", bad, "Specific error", red, include_customer_details=True)
    sheet("VALID_INVOICES", "#22A860", ok, "Detail", grn, include_customer_details=True)
    sheet("CREDIT_DEBIT_NOTES", "#F3A736", notes, "Note status / error", amb)
    wb.close()
    return path
