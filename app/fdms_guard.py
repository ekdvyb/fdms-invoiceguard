"""
FDMS InvoiceGuard v4  -  pick a branch, the app finds the fiscal day that needs checking.
Developer: ZEROBUG INC
"""
from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor, as_completed
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import fdms_core as core
from fdms_core import (APP_NAME, APP_VERSION, CLOSED, CLOSING, FAILED, OPEN, UNKNOWN, RECON_AUTO,
                       RECON_AUTO_FAILED, RECON_MANUAL, RECON_UNKNOWN, BranchError, BranchSession,
                       Decision, FiscalDay, Settings)

# ── design tokens ────────────────────────────────────────────────────────
C_BG, C_SIDE, C_PANEL, C_CARD = "#0E1116", "#12161D", "#161B22", "#1C2230"
C_BORDER, C_HOVER = "#2A3140", "#242C3B"
C_ACCENT, C_ACCENT_D = "#3B82F6", "#2563EB"
C_OK, C_BAD, C_WARN, C_INFO = "#22C55E", "#EF4444", "#F59E0B", "#38BDF8"
C_TEXT, C_SUB, C_MUTED = "#E6EAF2", "#9AA4B5", "#667085"
STATE_COLOR = {OPEN: C_INFO, CLOSING: C_WARN, CLOSED: C_OK, FAILED: C_BAD, UNKNOWN: C_MUTED}
RECON_COLOR = {RECON_AUTO: C_ACCENT, RECON_MANUAL: C_SUB, RECON_AUTO_FAILED: C_BAD, RECON_UNKNOWN: C_MUTED}
TINT = {"ok": "#10243F", "warn": "#3A2A0B", "none": "#1C2230", "err": "#3B1416"}
TINT_FG = {"ok": "#BBD7FF", "warn": "#FCD9A0", "none": C_SUB, "err": "#FFB4B4"}
ZIMRA_CHECK_MS = 60_000          # refresh the live ZIMRA indicator every minute


def fmt_dt(d):
    return d.strftime("%d %b %H:%M") if d else "—"


def open_path(p):
    try:
        if sys.platform == "win32":
            os.startfile(p)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception as e:  # noqa: BLE001
        messagebox.showerror("Open", str(e))


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = Settings()
        self.branches = core.load_branches()
        self.q: queue.Queue = queue.Queue()

        fams = set(tkfont.families())
        self.ff = next((f for f in ("Segoe UI", "Inter", "Cantarell", "Noto Sans", "DejaVu Sans") if f in fams), "TkDefaultFont")
        self.fm = next((f for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Liberation Mono") if f in fams), "TkFixedFont")

        root.title(f"{APP_NAME} {APP_VERSION}")
        root.geometry("1120x760")
        root.minsize(1000, 680)
        root.configure(bg=C_BG)
        self._set_icon()

        # state
        self.branch = ""
        self.gen = 0                      # probe generation, discards stale results
        self.days: list[FiscalDay] = []
        self.decision: Decision | None = None
        self.selected: FiscalDay | None = None
        self.running = False
        self.paused = threading.Event()
        self.abort = threading.Event()
        self.lock = threading.Lock()
        self.cnt = {"done": 0, "valid": 0, "invalid": 0, "total": 0}
        self.pending_bad: list[dict] = []
        self.output_file = ""
        self.t0 = 0.0
        self.pause_acc = 0.0
        self.pause_at = 0.0
        self.zimra = {"online": None, "detail": "not checked yet", "checked": 0.0}
        self.zimra_checking = False
        self.company_state: dict[str, bool] = {}
        self.company_gen = 0
        self.company_busy = False

        self._style()
        self._build()
        self.root.after(120, self._pump)
        self.root.after(250, self.check_zimra)
        # Credentials prompted per branch selection

    # ── setup ────────────────────────────────────────────────────────────
    def _set_icon(self):
        try:
            if sys.platform == "win32":
                self.root.iconbitmap(str(core.resource_path("fdms.ico")))
            else:
                self._icon = tk.PhotoImage(file=str(core.resource_path("fdms.png")))
                self.root.iconphoto(True, self._icon)
        except Exception:  # noqa: BLE001
            pass

    def F(self, size=10, bold=False):
        return (self.ff, size, "bold" if bold else "normal")

    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TProgressbar", troughcolor=C_CARD, background=C_ACCENT, bordercolor=C_CARD, lightcolor=C_ACCENT,
                    darkcolor=C_ACCENT, thickness=8)
        s.configure("TNotebook", background=C_BG, borderwidth=0, bordercolor=C_BG, lightcolor=C_BG, darkcolor=C_BG)
        s.configure("TNotebook.Tab", background=C_BG, foreground=C_SUB, padding=(16, 8), borderwidth=0, bordercolor=C_BG, lightcolor=C_BG, darkcolor=C_BG, font=self.F(10, True))
        s.map("TNotebook.Tab", background=[("selected", C_CARD)], foreground=[("selected", C_TEXT)], bordercolor=[("selected", C_CARD)], lightcolor=[("selected", C_CARD)], darkcolor=[("selected", C_CARD)])
        s.configure("Treeview", background=C_BG, fieldbackground=C_BG, foreground=C_TEXT, borderwidth=0, rowheight=26, font=self.F(9))
        s.configure("Treeview.Heading", background=C_CARD, foreground=C_SUB, borderwidth=0, font=self.F(9, True), relief="flat")
        s.map("Treeview", background=[("selected", C_ACCENT_D)])
        s.configure("Vertical.TScrollbar", background=C_CARD, troughcolor=C_BG, bordercolor=C_BG, arrowcolor=C_SUB)
        s.configure("TCombobox", fieldbackground=C_BG, background=C_CARD, foreground=C_TEXT, arrowcolor=C_SUB)

    def btn(self, parent, text, cmd, kind="ghost", **kw):
        bg, fg, hov = {"primary": (C_ACCENT, "#FFFFFF", C_ACCENT_D), "danger": (C_BAD, "#FFFFFF", "#DC2626"),
                       "ghost": (C_CARD, C_TEXT, C_HOVER), "warn": (C_WARN, "#1A1205", "#D97706")}[kind]
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=hov, activeforeground=fg,
                      relief="flat", bd=0, cursor="hand2", font=self.F(10, True), padx=18, pady=9,
                      disabledforeground=C_MUTED, highlightthickness=0, takefocus=0, **kw)
        b.bind("<Enter>", lambda e: b["state"] == "normal" and b.config(bg=hov))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        b._bg = bg
        return b

    # ── layout ───────────────────────────────────────────────────────────
    def _build(self):
        side = tk.Frame(self.root, bg=C_SIDE, width=270)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        head = tk.Frame(side, bg=C_SIDE)
        head.pack(fill="x", padx=18, pady=(20, 6))
        logo = tk.Canvas(head, width=38, height=38, bg=C_SIDE, highlightthickness=0)
        logo.pack(side="left")
        logo.create_polygon(19, 2, 36, 9, 36, 25, 19, 36, 2, 25, 2, 9, fill=C_ACCENT, outline="")
        logo.create_line(11, 19, 17, 25, 27, 13, fill="white", width=3, capstyle="round", joinstyle="round")
        t = tk.Frame(head, bg=C_SIDE)
        t.pack(side="left", padx=10)
        tk.Label(t, text="InvoiceGuard", font=self.F(14, True), bg=C_SIDE, fg=C_TEXT).pack(anchor="w")
        tk.Label(t, text=f"FDMS · {APP_VERSION}", font=self.F(8), bg=C_SIDE, fg=C_MUTED).pack(anchor="w")

        tk.Label(side, text="BRANCH", font=self.F(8, True), bg=C_SIDE, fg=C_MUTED).pack(anchor="w", padx=20, pady=(18, 4))
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *_: self._filter_branches())
        ent = tk.Entry(side, textvariable=self.var_search, bg=C_CARD, fg=C_TEXT, insertbackground=C_TEXT, relief="flat",
                       font=self.F(10), highlightthickness=1, highlightbackground=C_BORDER, highlightcolor=C_ACCENT)
        ent.pack(fill="x", padx=18, ipady=7)
        ent.bind("<Return>", lambda e: self._pick_first())
        ent.bind("<Down>", lambda e: (self.lb.focus_set(), self.lb.selection_set(0)))
        self.ent_search = ent

        lbf = tk.Frame(side, bg=C_SIDE)
        lbf.pack(fill="both", expand=True, padx=(14, 8), pady=(8, 8))
        self.lb = tk.Listbox(lbf, bg=C_SIDE, fg=C_SUB, selectbackground=C_ACCENT_D, selectforeground="#FFFFFF",
                             activestyle="none", relief="flat", highlightthickness=0, bd=0, font=self.F(10),
                             exportselection=False)
        sb = ttk.Scrollbar(lbf, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", self._on_pick)
        self.names = sorted(self.branches)
        self._filter_branches()

        foot = tk.Frame(side, bg=C_SIDE)
        foot.pack(fill="x", padx=18, pady=(0, 14))
        self.btn(foot, "⚙  Settings", self.open_settings).pack(fill="x")
        tk.Label(foot, text=f"{core.DEVELOPER}", font=self.F(8), bg=C_SIDE, fg=C_MUTED).pack(pady=(10, 0))

        tk.Frame(self.root, bg=C_BORDER, width=1).pack(side="left", fill="y")

        # main column
        main = tk.Frame(self.root, bg=C_BG)
        main.pack(side="left", fill="both", expand=True)

        top = tk.Frame(main, bg=C_BG)
        top.pack(fill="x", padx=26, pady=(22, 0))
        self.lbl_title = tk.Label(top, text="Select a branch", font=self.F(22, True), bg=C_BG, fg=C_TEXT)
        self.lbl_title.pack(side="left")
        self.chip = tk.Label(top, text="", font=self.F(9, True), bg=C_BG, fg=C_MUTED, padx=10, pady=3)
        self.chip.pack(side="left", padx=14)
        self.btn_refresh = self.btn(top, "↻  Re-check", self.refresh)
        self.btn_refresh.pack(side="right")
        self.btn_refresh.config(state="disabled")
        self.btn_company = self.btn(top, "  Set branch OFFLINE  ", self.toggle_company_offline, "warn")
        self.btn_company.pack(side="right", padx=(0, 10))
        self.btn_company.config(state="disabled")
        self.lbl_company = tk.Label(top, text="", font=self.F(9, True), bg=C_BG, fg=C_MUTED)
        self.lbl_company.pack(side="right", padx=(0, 12))

        # Live ZIMRA availability - red when the portal is down, with down-time.
        zf = tk.Frame(main, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        zf.pack(fill="x", padx=26, pady=(12, 0))
        self.zframe = zf
        self.zdot = tk.Label(zf, text="●", font=self.F(14, True), bg=C_CARD, fg=C_MUTED, width=2)
        self.zdot.pack(side="left", padx=(12, 2), pady=7)
        self.zlbl = tk.Label(zf, text="ZIMRA fdms.zimra.co.zw · checking…", font=self.F(9, True), bg=C_CARD,
                             fg=C_SUB, anchor="w")
        self.zlbl.pack(side="left", fill="x", expand=True, pady=7)
        self.ztime = tk.Label(zf, text="", font=self.F(9), bg=C_CARD, fg=C_MUTED, anchor="e")
        self.ztime.pack(side="left", padx=10)
        self.btn_zimra = self.btn(zf, "↻  Check now", self.check_zimra)
        self.btn_zimra.pack(side="right", padx=(6, 8), pady=5)

        self.banner = tk.Frame(main, bg=TINT["none"])
        self.banner.pack(fill="x", padx=26, pady=(14, 0))
        self.lbl_banner = tk.Label(self.banner, text="Choose a branch on the left. The app will connect, read the Fiscal Day "
                                   "Entry table and pick the day that needs verifying.", font=self.F(11), bg=TINT["none"],
                                   fg=TINT_FG["none"], anchor="w", justify="left", wraplength=760, padx=16, pady=12)
        self.lbl_banner.pack(fill="x")

        tk.Label(main, text="RECENT FISCAL DAYS  ·  click a day to scan it instead", font=self.F(8, True), bg=C_BG,
                 fg=C_MUTED).pack(anchor="w", padx=26, pady=(16, 6))
        self.timeline = tk.Frame(main, bg=C_BG, height=150)
        self.timeline.pack(fill="x", padx=26)
        self.timeline.pack_propagate(False)
        for i in range(5):
            self.timeline.columnconfigure(i, weight=1, uniform="d")
        self._render_cards()

        act = tk.Frame(main, bg=C_BG)
        act.pack(fill="x", padx=26, pady=(16, 0))
        self.btn_scan = self.btn(act, "SCAN", self.start_scan, "primary")
        self.btn_scan.pack(side="left")
        self.btn_scan.config(state="disabled", text="  Select a branch  ")
        self.btn_pause = self.btn(act, "⏸  Pause", self.toggle_pause)
        self.btn_pause.pack(side="left", padx=(10, 0))
        self.btn_pause.config(state="disabled")
        self.btn_abort = self.btn(act, "⏹  Stop", self.abort_scan)
        self.btn_abort.pack(side="left", padx=(10, 0))
        self.btn_abort.config(state="disabled")
        self.btn_folder = self.btn(act, "Open reports folder", lambda: (os.makedirs(self.report_dir(), exist_ok=True), open_path(self.report_dir())))
        self.btn_folder.pack(side="right")
        self.btn_report = self.btn(act, "Open report", lambda: open_path(self.output_file))
        self.btn_report.pack(side="right", padx=(0, 10))
        self.btn_report.config(state="disabled")

        stats = tk.Frame(main, bg=C_BG)
        stats.pack(fill="x", padx=26, pady=(16, 0))
        self.v_total, self.v_valid, self.v_bad = tk.StringVar(value="0"), tk.StringVar(value="0"), tk.StringVar(value="0")
        for i, (lab, var, col) in enumerate((("Scanned", self.v_total, C_ACCENT), ("Valid", self.v_valid, C_OK), ("Invalid", self.v_bad, C_BAD))):
            stats.columnconfigure(i, weight=1, uniform="s")
            card = tk.Frame(stats, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 10, 0))
            tk.Frame(card, bg=col, width=4).pack(side="left", fill="y")
            inner = tk.Frame(card, bg=C_CARD)
            inner.pack(side="left", padx=14, pady=10)
            tk.Label(inner, text=lab.upper(), font=self.F(8, True), bg=C_CARD, fg=C_SUB).pack(anchor="w")
            tk.Label(inner, textvariable=var, font=self.F(24, True), bg=C_CARD, fg=C_TEXT).pack(anchor="w")
        self.lbl_time = tk.Label(stats, text="00:00", font=(self.fm, 13), bg=C_BG, fg=C_SUB)
        self.lbl_time.grid(row=0, column=3, padx=(16, 0))

        pr = tk.Frame(main, bg=C_BG)
        pr.pack(fill="x", padx=26, pady=(14, 0))
        self.prog = ttk.Progressbar(pr, mode="determinate")
        self.prog.pack(side="left", fill="x", expand=True)
        self.lbl_pct = tk.Label(pr, text="0%", font=self.F(10, True), bg=C_BG, fg=C_ACCENT, width=6)
        self.lbl_pct.pack(side="left")

        nb = ttk.Notebook(main)
        nb.pack(fill="both", expand=True, padx=26, pady=(14, 22))
        logf = tk.Frame(nb, bg=C_BG)
        nb.add(logf, text="Activity")
        self.log = tk.Text(logf, bg=C_BG, fg=C_SUB, font=(self.fm, 9), relief="flat", state="disabled", wrap="word",
                           padx=12, pady=8, highlightthickness=0)
        self.log.pack(fill="both", expand=True)
        for tag, col in (("info", C_SUB), ("ok", C_OK), ("err", C_BAD), ("warn", C_WARN), ("dim", C_MUTED)):
            self.log.tag_configure(tag, foreground=col)

        badf = tk.Frame(nb, bg=C_BG)
        nb.add(badf, text="Failed invoices")
        self.tree = ttk.Treeview(badf, columns=("err", "url"), show="headings", selectmode="extended")
        self.tree.heading("err", text="Why it failed")
        self.tree.heading("url", text="Receipt URL")
        self.tree.column("err", width=360)
        self.tree.column("url", width=420)
        ts = ttk.Scrollbar(badf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ts.set)
        ts.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Control-c>", self._copy_selected)
        self.tree.bind("<Double-1>", lambda e: self._open_row())
        self.log_w(f"{APP_NAME} {APP_VERSION} ready.", "dim")

    # ── branch list ──────────────────────────────────────────────────────
    def _filter_branches(self):
        term = self.var_search.get().strip().lower()
        self.shown = [n for n in self.names if term in n.lower()]
        self.lb.delete(0, "end")
        for n in self.shown:
            self.lb.insert("end", "   " + n)
        self._paint_branch_marks()

    def _paint_branch_marks(self):
        marks = getattr(self, "marks", {})
        for i, n in enumerate(self.shown):
            if n in marks:
                self.lb.itemconfig(i, fg=marks[n])
            if n == self.branch:
                self.lb.selection_clear(0, "end")
                self.lb.selection_set(i)

    def _pick_first(self):
        if self.shown:
            self._select_branch_by_name(self.shown[0])

    def _on_pick(self, _e=None):
        sel = self.lb.curselection()
        if sel and not self.running:
            self._select_branch_by_name(self.shown[sel[0]])
        elif sel and self.running:
            messagebox.showinfo("Scan running", "Stop the current scan before switching branch.")
            self._paint_branch_marks()

    def _select_branch_by_name(self, name):
        if name not in self.branches or self.running:
            return
        # Always prompt for SQL credentials when switching to a branch
        self._clear_creds()
        if not self._prompt_credentials(name):
            return
        self.branch = name
        self.settings["last_branch"] = name
        try:
            self.settings.save()
        except OSError:
            pass
        self.lbl_title.config(text=name)
        self._paint_branch_marks()
        self._load_company_state(name)
        self.refresh()

    def _clear_creds(self):
        try:
            if hasattr(self, 'settings'):
                if 'sql_user' in self.settings:
                    self.settings.pop('sql_user', None)
                if 'sql_password' in self.settings:
                    self.settings.pop('sql_password', None)
        except Exception:
            pass

    def _prompt_credentials(self, branch_name):
        s = self.settings
        d = self._dialog(f"SQL Login - {branch_name}", 520, 340)
        tk.Label(d, text="SQL Authentication Required", font=self.F(16, True), bg=C_PANEL, fg=C_TEXT).pack(anchor="w", padx=32, pady=(28, 6))
        tk.Label(d, text=f"Enter your SQL Server Username and Password for {branch_name}.\nThese credentials are not saved to settings.", bg=C_PANEL, fg=C_SUB, font=self.F(9), justify="left", wraplength=460).pack(anchor="w", padx=32)
        g = tk.Frame(d, bg=C_PANEL)
        g.pack(fill="x", padx=32, pady=22)
        g.columnconfigure(1, weight=1)
        vu = tk.StringVar(value="")
        vp = tk.StringVar(value="")
        tk.Label(g, text="SQL Username", bg=C_PANEL, fg=C_TEXT, font=self.F(10)).grid(row=0, column=0, sticky="w", pady=8, padx=(0, 20))
        eu = tk.Entry(g, textvariable=vu, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, relief="flat", font=self.F(10), highlightthickness=1, highlightbackground=C_BORDER, highlightcolor=C_ACCENT)
        eu.grid(row=0, column=1, sticky="ew", ipady=8)
        tk.Label(g, text="SQL Password", bg=C_PANEL, fg=C_TEXT, font=self.F(10)).grid(row=1, column=0, sticky="w", pady=8, padx=(0, 20))
        ep = tk.Entry(g, textvariable=vp, show="•", bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, relief="flat", font=self.F(10), highlightthickness=1, highlightbackground=C_BORDER, highlightcolor=C_ACCENT)
        ep.grid(row=1, column=1, sticky="ew", ipady=8)
        ok = {"go": False}

        def save():
            u = vu.get().strip()
            p = vp.get()
            if not u or p == "":
                messagebox.showwarning("Missing Credentials", "Please enter both SQL Username and SQL Password.", parent=d)
                return
            s["sql_user"] = u
            s["sql_password"] = p
            # Ensure not persisted
            try:
                for k in ("sql_user", "sql_password"):
                    if k in s:
                        s.pop(k, None)
                s.save()
            except Exception:
                pass
            # Re-add for current session only
            s["sql_user"] = u
            s["sql_password"] = p
            ok["go"] = True
            d.destroy()

        bar = tk.Frame(d, bg=C_PANEL)
        bar.pack(fill="x", padx=32, pady=14)
        self.btn(bar, "Login", save, "primary").pack(side="right")
        self.btn(bar, "Cancel", d.destroy).pack(side="right", padx=(0, 10))
        eu.focus_set()
        d.bind('<Return>', lambda e: save())
        d.wait_window()
        return ok["go"]

    # ── probe ────────────────────────────────────────────────────────────
    def refresh(self):
        if not self.branch or self.running:
            return
        if not self.settings.get("sql_user") or self.settings.get("sql_password") == "":
            if not self._prompt_credentials(self.branch):
                return
        self.gen += 1
        gen, name = self.gen, self.branch
        self.days, self.decision, self.selected = [], None, None
        self._render_cards()
        self._set_chip("Connecting…", C_WARN)
        self._set_banner("Connecting and reading the fiscal day history…", "none")
        self.btn_scan.config(state="disabled", text="  Checking…  ")
        self.btn_refresh.config(state="disabled")
        self.log_w(f"Checking {name}…", "info")
        threading.Thread(target=self._probe_thread, args=(gen, name), daemon=True).start()

    def _probe_thread(self, gen, name):
        sess = BranchSession(name, self.branches[name], self.settings, lambda m, t="info": self.q.put(("log", (m, t))))
        try:
            days, dec = sess.probe()
            self.q.put(("probe", (gen, days, dec, sorted(sess.unmapped_raw), sess.fiscal_table)))
        except Exception as e:  # noqa: BLE001
            msg = sess.safe(e) if not isinstance(e, BranchError) else str(e)
            self.q.put(("probe_err", (gen, msg)))
        finally:
            sess.close()

    def _on_probe(self, gen, days, dec, unmapped, table):
        if gen != self.gen:
            return
        self.days, self.decision = days, dec
        self.selected = dec.target
        n = self.settings["history_days"]
        self._render_cards()
        self._set_chip("● Connected", C_OK)
        self.btn_refresh.config(state="normal")
        self._set_banner(dec.reason, dec.level if dec.level != "ok" else ("warn" if dec.target and dec.target.state == FAILED else "ok"))
        self._mark_branch(dec)
        self.log_w(f"{self.branch}: {len(days)} fiscal days read from '{table}'.", "ok")
        self.log_w(dec.reason, "warn" if dec.target else "info")
        if unmapped and dec.current and dec.current.state == UNKNOWN:
            self._ask_status_map(unmapped)
        self._sync_scan_button()
        if self.settings["auto_scan"] and dec.target:
            self.start_scan()

    def _on_probe_err(self, gen, msg):
        if gen != self.gen:
            return
        self._set_chip("● Unreachable", C_BAD)
        low = str(msg).lower()
        if "login" in low or "password" in low or "authentication" in low or "sa" in low and "login" in low or "access denied" in low:
            self._set_banner(f"Login failed for {self.branch}.\n{msg[:400]}", "err")
        elif "timeout" in low or "network" in low or "could not open" in low or "unreachable" in low or "ip" in low:
            self._set_banner(f"Server unreachable for {self.branch}.\n{msg[:400]}", "err")
        else:
            self._set_banner(f"Could not read {self.branch}.\n{msg[:500]}", "err")
        self.btn_scan.config(state="disabled", text="  Unavailable  ")
        self.btn_refresh.config(state="normal")
        self.marks = getattr(self, "marks", {}) | {self.branch: C_MUTED}
        self._paint_branch_marks()
        self.log_w(f"{self.branch}: {msg[:300]}", "err")

    def _mark_branch(self, dec):
        col = C_BAD if (dec.target and dec.target.state == FAILED) else (C_OK if dec.current and dec.current.state == CLOSED else C_INFO)
        self.marks = getattr(self, "marks", {}) | {self.branch: col}
        self._paint_branch_marks()

    # ── timeline ─────────────────────────────────────────────────────────
    def _render_cards(self):
        for w in self.timeline.winfo_children():
            w.destroy()
        shown = self.days[: self.settings["history_days"]]
        # make sure the chosen day is visible even if it is older than the strip
        if self.selected and self.selected.day_no not in {d.day_no for d in shown}:
            shown = shown[:-1] + [self.selected] if len(shown) >= 5 else shown + [self.selected]
        for i in range(5):
            if i < len(shown):
                self._card(i, shown[i])
            else:
                ph = tk.Frame(self.timeline, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1)
                ph.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))

    def _card(self, col, d: FiscalDay):
        is_sel = self.selected is not None and d.day_no == self.selected.day_no
        is_rec = self.decision is not None and self.decision.target is not None and d.day_no == self.decision.target.day_no
        edge = C_ACCENT if is_sel else C_BORDER
        f = tk.Frame(self.timeline, bg=C_CARD, highlightbackground=edge, highlightthickness=2 if is_sel else 1, cursor="hand2")
        f.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
        top = tk.Frame(f, bg=C_CARD)
        top.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(top, text=f"DAY {d.day_no}", font=self.F(10, True), bg=C_CARD, fg=C_TEXT).pack(side="left")
        if is_rec:
            tk.Label(top, text="SCAN", font=self.F(7, True), bg=C_ACCENT, fg="white", padx=5).pack(side="right")
        tk.Label(f, text=" " + d.label.upper() + " ", font=self.F(8, True), bg=STATE_COLOR[d.state],
                 fg="#0B0F14" if d.state in (CLOSED, OPEN, CLOSING) else "white").pack(anchor="w", padx=12, pady=(6, 3))
        recon_fg = RECON_COLOR.get(d.recon, C_MUTED)
        tk.Label(f, text=f"Recon  {d.recon_label}", font=self.F(8, True), bg=C_CARD, fg=recon_fg).pack(anchor="w", padx=12)
        tk.Label(f, text=f"Open   {fmt_dt(d.opened)}", font=self.F(8), bg=C_CARD, fg=C_SUB).pack(anchor="w", padx=12, pady=(3, 0))
        tk.Label(f, text=f"Close  {fmt_dt(d.closed)}", font=self.F(8), bg=C_CARD, fg=C_SUB).pack(anchor="w", padx=12)
        inv = "—" if d.invoices is None else f"{d.invoices:,} invoices"
        tk.Label(f, text=inv, font=self.F(9, True), bg=C_CARD, fg=C_TEXT).pack(anchor="w", padx=12, pady=(3, 0))

        def click(_e, day=d):
            if self.running:
                return
            self.selected = day
            self._render_cards()
            self._sync_scan_button()

        def bind(w):
            w.bind("<Button-1>", click)
            for c in w.winfo_children():
                bind(c)
        bind(f)

    def _sync_scan_button(self):
        if self.running:
            return
        if self.selected:
            self.btn_scan.config(state="normal", text=f"  SCAN DAY {self.selected.day_no}  ")
        else:
            self.btn_scan.config(state="disabled", text="  No day selected  ")

    def _set_chip(self, text, color):
        self.chip.config(text=text, fg=color)

    def _set_banner(self, text, level):
        self.banner.config(bg=TINT[level])
        self.lbl_banner.config(text=text, bg=TINT[level], fg=TINT_FG[level])

    # ── ZIMRA availability (live indicator) ──────────────────────────────
    def _save_settings_quiet(self):
        """Persist the down timestamp without ever writing the session credentials."""
        creds = {k: self.settings.pop(k) for k in ("sql_user", "sql_password") if k in self.settings}
        try:
            self.settings.save()
        except OSError:
            pass
        finally:
            self.settings.update(creds)

    def check_zimra(self):
        if self.zimra_checking:
            return
        self.zimra_checking = True
        if self.zimra["online"] is None:
            self.log_w("Pinging fdms.zimra.co.zw for availability…", "info")
        self.zlbl.config(text="ZIMRA fdms.zimra.co.zw · checking…", fg=C_SUB)
        threading.Thread(target=self._zimra_thread, daemon=True).start()

    def _zimra_thread(self):
        try:
            res = core.ping_zimra(timeout=8)
        except Exception as e:  # noqa: BLE001
            res = {"online": False, "detail": str(e)[:200], "checked": time.time()}
        self.q.put(("zimra", res))

    def _on_zimra(self, res):
        self.zimra_checking = False
        prev, now = self.zimra["online"], bool(res["online"])
        down_since = float(self.settings.get("zimra_down_since") or 0)
        checked = float(res["checked"] or time.time())
        if now:
            if down_since:
                self.settings["zimra_down_since"] = 0.0
                self._save_settings_quiet()
            bg, edge, fg = C_CARD, C_BORDER, C_OK
            text = "ZIMRA ONLINE · fdms.zimra.co.zw · ready to check invoices"
            stamp = "checked " + time.strftime("%H:%M:%S", time.localtime(checked))
            if prev is not True:
                self.log_w("ZIMRA portal is ONLINE" + (" again" if prev is False else "")
                           + " - invoice checking enabled.", "ok")
        else:
            if prev is not False or not down_since:
                down_since = checked
                self.settings["zimra_down_since"] = down_since
                self._save_settings_quiet()
            bg, edge, fg = TINT["err"], C_BAD, TINT_FG["err"]
            text = f"ZIMRA OFFLINE · fdms.zimra.co.zw · {res['detail']}"
            elapsed = max(0, int(time.time() - down_since))
            dur = f"{elapsed // 3600}h {(elapsed % 3600) // 60}m" if elapsed >= 3600 else f"{elapsed // 60}m"
            stamp = "down since " + time.strftime("%H:%M:%S", time.localtime(down_since)) + f" ({dur} ago)"
            if prev is not False:
                self.log_w(f"ZIMRA portal is OFFLINE ({res['detail']}). Invoice checking disabled.", "err")
        self.zimra.update(online=now, detail=res["detail"], checked=checked)
        self.zframe.config(bg=bg, highlightbackground=edge)
        for w in (self.zdot, self.zlbl, self.ztime):
            w.config(bg=bg)
        self.zdot.config(fg=fg)
        self.zlbl.config(text=text, fg=fg)
        self.ztime.config(text=stamp, fg=fg)
        self.root.after(ZIMRA_CHECK_MS, self.check_zimra)

    # ── branch Company Information offline marker ────────────────────────
    def _load_company_state(self, name):
        self.company_gen += 1
        gen = self.company_gen
        self.company_state.pop(name, None)
        self.company_busy = False
        self.btn_company.config(state="disabled", text="  Reading status…  ")
        self.lbl_company.config(text="Branch: …", fg=C_MUTED)
        threading.Thread(target=self._company_thread, args=(gen, name, None), daemon=True).start()

    def _company_thread(self, gen, name, new_value):
        sess = BranchSession(name, self.branches[name], self.settings,
                             lambda m, t="info": self.q.put(("log", (m, t))))
        try:
            value = sess.company_offline() if new_value is None else sess.set_company_offline(new_value)
            self.q.put(("company", (gen, name, value, new_value is not None)))
        except Exception as e:  # noqa: BLE001
            msg = sess.safe(e) if not isinstance(e, BranchError) else str(e)
            self.q.put(("company_err", (gen, name, msg)))
        finally:
            sess.close()

    def _on_company(self, gen, name, offline, wrote):
        if gen != self.company_gen:
            return
        offline = bool(offline)
        self.company_state[name] = offline
        self.company_busy = False
        self.btn_company.config(state="normal", text="  Set branch ONLINE  " if offline else "  Set branch OFFLINE  ")
        self.lbl_company.config(text="Branch: OFFLINE" if offline else "Branch: ONLINE",
                                fg=C_BAD if offline else C_OK)
        self.log_w(f"{name}: Company Information [offline] = {1 if offline else 0}"
                   + (" (saved)" if wrote else ""), "warn" if offline else "ok")

    def _on_company_err(self, gen, name, msg):
        if gen != self.company_gen:
            return
        self.company_busy = False
        self.company_state.pop(name, None)
        self.btn_company.config(state="normal", text="  Retry branch status  ")
        self.lbl_company.config(text="Branch: unknown", fg=C_MUTED)
        self.log_w(f"{name}: Company Information: {msg[:300]}", "err")
        messagebox.showerror("Company Information", f"Could not read/update {name}.\n\n{msg[:500]}", parent=self.root)

    def toggle_company_offline(self):
        if not self.branch or self.company_busy:
            return
        if not self.settings.get("sql_user") or self.settings.get("sql_password") == "":
            if not self._prompt_credentials(self.branch):
                return
        current = self.company_state.get(self.branch)
        if current is None:
            self._load_company_state(self.branch)
            return
        new = not current
        table = core.company_table_name(self.branches[self.branch])
        label = "OFFLINE (offline = 1)" if new else "ONLINE (offline = 0)"
        if not messagebox.askyesno("Change branch status",
                                   f"Mark {self.branch} {label}?\n\n{table}", parent=self.root):
            return
        self.company_busy = True
        self.company_gen += 1
        gen = self.company_gen
        self.btn_company.config(state="disabled", text="  Saving…  ")
        threading.Thread(target=self._company_thread, args=(gen, self.branch, new), daemon=True).start()

    # ── scanning ─────────────────────────────────────────────────────────
    def report_dir(self):
        return self.settings["report_dir"] or str(core.default_report_dir())

    def start_scan(self):
        if self.running or not self.selected or not self.branch:
            return
        if self.zimra["online"] is False:
            since = time.strftime("%H:%M:%S", time.localtime(float(self.settings.get("zimra_down_since") or 0)))
            messagebox.showerror("ZIMRA offline",
                f"ZIMRA seems to be offline (fdms.zimra.co.zw) since {since}.\n\n"
                "Invoice checking is disabled. Check again later when the ZIMRA indicator says ONLINE.",
                parent=self.root)
            self.log_w("Scan cancelled: ZIMRA portal is offline.", "err")
            return
        if self.zimra["online"] is None:
            self.check_zimra()
            messagebox.showinfo("Checking ZIMRA",
                "Still checking whether ZIMRA is online. Please try again in a moment.", parent=self.root)
            return
        if not self.settings.get("sql_user") or self.settings.get("sql_password") == "":
            if not self._prompt_credentials(self.branch):
                return
        day = self.selected.day_no
        try:
            sess_chk = BranchSession(self.branch, self.branches[self.branch], self.settings)
            chk = sess_chk.check_zimra_export(day)
            sess_chk.close()
            if chk and chk.get("ok") is False:
                total = chk.get("not_exported") or chk.get("total") or 0
                messagebox.showerror("Not submitted to ZIMRA",
                    f"ERROR: {total} invoice(s) for Fiscal Day {day} on {self.branch} have NOT been sent to ZIMRA.\n\n"
                    f"Column: [FDMS Exported to Zimra] = 0 (not submitted).\n\n"
                    "Please submit/export these invoices to ZIMRA first before scanning/verifying.")
                return
        except Exception:
            pass
        safe = re.sub(r"[^\w\-]+", "_", self.branch)
        self.output_file = os.path.join(self.report_dir(), f"ZIMRA_Audit_{safe}_Day_{day}.xlsx")
        self.cnt = {"done": 0, "valid": 0, "invalid": 0, "total": 0}
        self.pending_bad.clear()
        self.tree.delete(*self.tree.get_children())
        self.v_total.set("0"); self.v_valid.set("0"); self.v_bad.set("0")
        self.prog.config(value=0, maximum=1)
        self.lbl_pct.config(text="0%")
        self.running = True
        self.abort.clear(); self.paused.clear()
        self.pause_acc = 0.0
        self.t0 = time.time()
        self.btn_scan.config(state="disabled", text="  Scanning…  ")
        self.btn_pause.config(state="normal", text="⏸  Pause")
        self.btn_abort.config(state="normal", bg=C_BAD, fg="white")
        self.btn_refresh.config(state="disabled")
        self.btn_report.config(state="disabled")
        self._set_chip("● Scanning", C_WARN)
        threading.Thread(target=self._scan_thread, args=(self.branch, day), daemon=True).start()
        self._tick()

    def _scan_thread(self, name, day):
        sess = BranchSession(name, self.branches[name], self.settings, lambda m, t="info": self.q.put(("log", (m, t))))
        try:
            self.q.put(("log", (f"Reading QR codes for fiscal day {day}…", "info")))
            urls = sess.qr_urls(day)
            sess.close()
            if not urls:
                raise BranchError(f"No FDMS QR codes stored for fiscal day {day}.")
            with self.lock:
                self.cnt["total"] = len(urls)
            self.q.put(("total", len(urls)))
            self.q.put(("log", (f"{len(urls):,} receipts to verify with ZIMRA.", "ok")))
        except Exception as e:  # noqa: BLE001
            sess.close()
            self.q.put(("scan_fail", sess.safe(e) if not isinstance(e, BranchError) else str(e)))
            return

        results = []
        session = core.make_session(int(self.settings["workers"]) + 5)
        workers = max(1, min(60, int(self.settings["workers"])))

        def work(u):
            while self.paused.is_set() and not self.abort.is_set():
                time.sleep(0.2)
            if self.abort.is_set():
                return None
            r = core.verify_receipt(session, u)
            with self.lock:
                self.cnt["done"] += 1
                if r["Valid"]:
                    self.cnt["valid"] += 1
                else:
                    self.cnt["invalid"] += 1
                    self.pending_bad.append(r)
            return r

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(work, u) for u in urls]
            for f in as_completed(futs):
                r = f.result()
                if r:
                    results.append(r)
        aborted = self.abort.is_set()
        try:
            if results:
                meta = {"Fiscal day status": self.selected.label if self.selected else "",
                        "Reconciliation mode": self.selected.recon_label if self.selected else "",
                        "Scan stopped early": "YES" if aborted else "no"}
                core.write_report(Path(self.output_file), name, day, results, meta)
        except Exception as e:  # noqa: BLE001
            self.q.put(("scan_fail", f"Could not save the report: {e}"))
            return
        self.q.put(("scan_done", (aborted, bool(results))))

    def toggle_pause(self):
        if not self.running:
            return
        if self.paused.is_set():
            self.paused.clear()
            self.pause_acc += time.time() - self.pause_at
            self.btn_pause.config(text="⏸  Pause")
            self._set_chip("● Scanning", C_WARN)
            self.log_w("Resumed.", "info")
        else:
            self.paused.set()
            self.pause_at = time.time()
            self.btn_pause.config(text="▶  Resume")
            self._set_chip("● Paused", C_MUTED)
            self.log_w("Paused.", "warn")

    def abort_scan(self):
        if self.running and messagebox.askyesno("Stop scan", "Stop now? Results gathered so far will still be saved."):
            self.abort.set()
            self.paused.clear()
            self.btn_abort.config(state="disabled")
            self.log_w("Stopping…", "warn")

    def _tick(self):
        if not self.running:
            return
        if not self.paused.is_set():
            e = int(time.time() - self.t0 - self.pause_acc)
            self.lbl_time.config(text=f"{e // 60:02d}:{e % 60:02d}")
        self.root.after(500, self._tick)

    def _finish_scan(self, aborted, saved):
        self.running = False
        self.btn_pause.config(state="disabled", text="⏸  Pause")
        self.btn_abort.config(state="disabled", bg=C_CARD, fg=C_TEXT)
        self.btn_refresh.config(state="normal")
        self._set_chip("● Connected", C_OK)
        self._sync_scan_button()
        v, b = self.cnt["valid"], self.cnt["invalid"]
        if saved:
            self.btn_report.config(state="normal")
            self.log_w(f"Report saved: {self.output_file}", "ok")
            if self.cnt["total"]:
                self.prog.config(value=self.cnt["done"])
            if messagebox.askyesno("Scan finished" if not aborted else "Scan stopped",
                                   f"{self.branch} · fiscal day {self.selected.day_no}\n\n"
                                   f"   Valid:    {v:,}\n   Invalid:  {b:,}\n\nOpen the report now?"):
                open_path(self.output_file)

    # ── queue pump (all UI updates happen here, on the Tk thread) ─────────
    def _pump(self):
        try:
            for _ in range(200):
                kind, p = self.q.get_nowait()
                if kind == "log":
                    self.log_w(*p)
                elif kind == "probe":
                    self._on_probe(*p)
                elif kind == "probe_err":
                    self._on_probe_err(*p)
                elif kind == "zimra":
                    self._on_zimra(p)
                elif kind == "company":
                    self._on_company(*p)
                elif kind == "company_err":
                    self._on_company_err(*p)
                elif kind == "total":
                    self.prog.config(maximum=p)
                elif kind == "scan_done":
                    self._finish_scan(*p)
                elif kind == "scan_fail":
                    self.running = False
                    self.btn_pause.config(state="disabled")
                    self.btn_abort.config(state="disabled", bg=C_CARD, fg=C_TEXT)
                    self.btn_refresh.config(state="normal")
                    self._set_chip("● Error", C_BAD)
                    self._sync_scan_button()
                    self.log_w(p, "err")
                    messagebox.showerror("Scan failed", p[:600])
        except queue.Empty:
            pass
        if self.running or self.cnt["done"]:
            with self.lock:
                c = dict(self.cnt)
                bad, self.pending_bad = self.pending_bad, []
            self.v_total.set(f"{c['done']:,}")
            self.v_valid.set(f"{c['valid']:,}")
            self.v_bad.set(f"{c['invalid']:,}")
            if c["total"]:
                self.prog.config(value=c["done"])
                self.lbl_pct.config(text=f"{int(c['done'] * 100 / c['total'])}%")
            for r in bad[:150]:
                self.tree.insert("", "end", values=(r["Detail"][:160].replace("\n", " "), r["URL"]))
                if len(self.tree.get_children()) <= 200:
                    self.log_w(f"✗ {r['Detail'][:70].replace(chr(10), ' ')}  {r['URL'][-40:]}", "err")
        self.root.after(120, self._pump)

    def log_w(self, msg, tag="info"):
        self.log.configure(state="normal")
        self.log.insert("end", f"[{time.strftime('%H:%M:%S')}]  {msg}\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _copy_selected(self, _e=None):
        rows = [self.tree.item(i)["values"] for i in self.tree.selection()] or [self.tree.item(i)["values"] for i in self.tree.get_children()]
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(f"{r[1]}\t{r[0]}" for r in rows))

    def _open_row(self):
        for i in self.tree.selection()[:1]:
            webbrowser.open(self.tree.item(i)["values"][1])

    # ── dialogs ──────────────────────────────────────────────────────────
    def _dialog(self, title, w=520, h=420):
        d = tk.Toplevel(self.root)
        d.title(title)
        d.configure(bg=C_PANEL)
        d.transient(self.root)
        # Build the contents off-screen, then map and grab.  Calling grab_set()
        # on a toplevel the window manager has not mapped yet raises TclError
        # on KWin/Wayland ("grab failed: window not viewable"), which used to
        # abort this method before the caller could add any widgets - leaving a
        # blank dialog with nothing but its title.
        d.withdraw()

        def _show():
            if not d.winfo_exists():
                return
            d.update_idletasks()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            x = rx + max(0, (rw - w) // 2)
            y = ry + max(0, (rh - h) // 3)
            d.geometry(f"{w}x{h}+{x}+{y}")
            d.deiconify()
            d.lift()
            try:
                d.wait_visibility()
            except tk.TclError:
                pass

            def _grab():
                if not d.winfo_exists():
                    return
                try:
                    d.grab_set()
                except tk.TclError:
                    d.after(120, _grab)   # retry until the WM has mapped it

            _grab()
            try:
                d.focus_force()
            except tk.TclError:
                pass

        d.after_idle(_show)
        return d

    def _field(self, parent, label, var, row, show=None, width=34):
        tk.Label(parent, text=label, bg=C_PANEL, fg=C_SUB, font=self.F(9)).grid(row=row, column=0, sticky="w", pady=7, padx=(0, 14))
        e = tk.Entry(parent, textvariable=var, show=show, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, relief="flat",
                     font=self.F(10), width=width, highlightthickness=1, highlightbackground=C_BORDER, highlightcolor=C_ACCENT)
        e.grid(row=row, column=1, sticky="ew", ipady=5)
        return e

    def open_settings(self, first_run=False):
        d = self._dialog("Settings", 560, 680)
        tk.Label(d, text="Settings", font=self.F(16, True), bg=C_PANEL, fg=C_TEXT).pack(anchor="w", padx=24, pady=(20, 2))
        tk.Label(d, text=("Enter the SQL login once. After that you only ever pick a branch." if first_run else
                          "Saved for this user only. Use a read-only SQL login."), bg=C_PANEL, fg=C_SUB, font=self.F(9),
                 wraplength=500, justify="left").pack(anchor="w", padx=24)
        g = tk.Frame(d, bg=C_PANEL)
        g.pack(fill="x", padx=24, pady=14)
        g.columnconfigure(1, weight=1)
        s = self.settings
        v = {k: tk.StringVar(value=str(s[k])) for k in ("report_dir", "workers", "search_depth")}
        v["report_dir"].set(s["report_dir"] or str(core.default_report_dir()))
        self._field(g, "Reports folder", v["report_dir"], 0)
        tk.Button(g, text="…", command=lambda: v["report_dir"].set(filedialog.askdirectory() or v["report_dir"].get()),
                  bg=C_CARD, fg=C_TEXT, relief="flat", bd=0, padx=8).grid(row=0, column=2, padx=(6, 0))
        self._field(g, "Parallel ZIMRA checks", v["workers"], 1, width=8)
        self._field(g, "History searched (rows)", v["search_depth"], 2, width=8)
        auto = tk.BooleanVar(value=bool(s["auto_scan"]))
        tk.Checkbutton(g, text="Start scanning automatically once the day is found", variable=auto, bg=C_PANEL, fg=C_TEXT,
                       selectcolor=C_BG, activebackground=C_PANEL, activeforeground=C_TEXT, font=self.F(9)
                       ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

        tk.Label(d, text="Status mapping (only needed if the status column holds numbers)  one per line:  3=FAILED",
                 bg=C_PANEL, fg=C_SUB, font=self.F(9)).pack(anchor="w", padx=24, pady=(6, 3))
        txt = tk.Text(d, height=4, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, relief="flat", font=(self.fm, 9),
                      highlightthickness=1, highlightbackground=C_BORDER)
        txt.pack(fill="x", padx=24)
        txt.insert("1.0", "\n".join(f"{k}={val}" for k, val in (s["status_map"] or {}).items()))

        tk.Label(d, text="Reconciliation mapping (only if the Reconciliation Mode column holds numbers)  one per line:  0=MANUAL",
                 bg=C_PANEL, fg=C_SUB, font=self.F(9)).pack(anchor="w", padx=24, pady=(10, 3))
        txt_recon = tk.Text(d, height=3, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, relief="flat", font=(self.fm, 9),
                            highlightthickness=1, highlightbackground=C_BORDER)
        txt_recon.pack(fill="x", padx=24)
        txt_recon.insert("1.0", "\n".join(f"{k}={val}" for k, val in (s["recon_map"] or {}).items()))

        def save():
            try:
                for k in ("sql_user", "sql_password"):
                    if k in s:
                        s.pop(k, None)
                s["report_dir"] = v["report_dir"].get().strip()
                s["workers"] = max(1, min(60, int(v["workers"].get())))
                s["search_depth"] = max(50, int(v["search_depth"].get()))
                s["auto_scan"] = bool(auto.get())
                sm = {}
                for ln in txt.get("1.0", "end").splitlines():
                    if "=" in ln:
                        a, b = ln.split("=", 1)
                        if a.strip() and b.strip().upper() in (OPEN, CLOSING, CLOSED, FAILED):
                            sm[a.strip()] = b.strip().upper()
                s["status_map"] = sm
                rm = {}
                for ln in txt_recon.get("1.0", "end").splitlines():
                    if "=" in ln:
                        a, b = ln.split("=", 1)
                        if a.strip() and b.strip().upper() in (RECON_AUTO, RECON_MANUAL, RECON_AUTO_FAILED):
                            rm[a.strip()] = b.strip().upper()
                s["recon_map"] = rm
                s.save()
            except (ValueError, OSError) as e:
                messagebox.showerror("Settings", str(e), parent=d)
                return
            d.destroy()
            if self.branch:
                self.refresh()
        bar = tk.Frame(d, bg=C_PANEL)
        bar.pack(fill="x", padx=24, pady=18, side="bottom")
        self.btn(bar, "Save", save, "primary").pack(side="right")
        self.btn(bar, "Cancel", d.destroy).pack(side="right", padx=(0, 10))

    def _ask_status_map(self, raws):
        d = self._dialog("Teach InvoiceGuard the status values", 560, 120 + 62 * len(raws) + 60)
        tk.Label(d, text="The status column holds numbers", font=self.F(14, True), bg=C_PANEL, fg=C_TEXT).pack(anchor="w", padx=24, pady=(18, 2))
        tk.Label(d, text="Tell me what each value means (one-time). Examples from the table are shown to help.",
                 bg=C_PANEL, fg=C_SUB, font=self.F(9), wraplength=500, justify="left").pack(anchor="w", padx=24)
        g = tk.Frame(d, bg=C_PANEL)
        g.pack(fill="x", padx=24, pady=12)
        vars_ = {}
        for i, raw in enumerate(raws):
            ex = [x for x in self.days if x.raw_status == raw][:3]
            hint = ", ".join(f"day {x.day_no} ({'closed ' + fmt_dt(x.closed) if x.closed else 'no close time'})" for x in ex)
            tk.Label(g, text=f"Value  {raw}", bg=C_PANEL, fg=C_TEXT, font=self.F(10, True)).grid(row=i * 2, column=0, sticky="w")
            vv = tk.StringVar(value="CLOSED")
            ttk.Combobox(g, textvariable=vv, values=[OPEN, CLOSING, CLOSED, FAILED], state="readonly", width=12).grid(row=i * 2, column=1, padx=12)
            tk.Label(g, text=hint, bg=C_PANEL, fg=C_MUTED, font=self.F(8)).grid(row=i * 2 + 1, column=0, columnspan=2, sticky="w", pady=(0, 8))
            vars_[raw] = vv

        def ok():
            self.settings["status_map"] = {**self.settings["status_map"], **{k: x.get() for k, x in vars_.items()}}
            try:
                self.settings.save()
            except OSError:
                pass
            d.destroy()
            self.refresh()
        self.btn(d, "Save mapping", ok, "primary").pack(side="bottom", pady=16)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
