"""
FDMS InvoiceGuard v3.2
Developer: ZEROBUG INC
UI: Modern Dark Dashboard Theme (Hidden IP Architecture)
"""

import sys
import os
import time
import threading
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import tkinter as tk
from tkinter import messagebox, ttk

# ─────────────────────────────────────────────
#  DESIGN TOKENS (Dark Grey Theme)
# ─────────────────────────────────────────────
APP_NAME    = "FDMS InvoiceGuard"
APP_VERSION = "v3.2"

# Professional Dark Grey Palette
C_BG      = "#121212"
C_PANEL   = "#1A1A1A"
C_SURFACE = "#252526"
C_BORDER  = "#3E3E42"
C_ACCENT  = "#2F81F7"
C_SUCCESS = "#22A860"
C_DANGER  = "#E54D4D"
C_WARN    = "#F3A736"
C_TEXT    = "#F0F0F0"
C_LIGHT   = "#FFFFFF"
C_SUBTEXT = "#A0A0A5"
C_MUTED   = "#6D6D70"

F_TITLE = ("Segoe UI", 18, "bold")
F_SUB   = ("Segoe UI", 9)
F_BODY  = ("Segoe UI", 10)
F_BOLD  = ("Segoe UI", 10, "bold")
F_MONO  = ("Consolas", 9)
F_STATL = ("Segoe UI", 11, "bold")
F_STAT  = ("Segoe UI", 36, "bold")
F_BTN   = ("Segoe UI", 11, "bold")
F_BADGE = ("Segoe UI", 8, "bold")

# ─────────────────────────────────────────────
#  BRANCH CONFIGURATION
# ─────────────────────────────────────────────
BRANCH_CONFIG = {
    "BeitBridge": {
        "db": "BBG-2024", "ip": "10.10.140.2",
        "posted_table": "N RICHARDS BEITBRIDGE - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS BEITBRIDGE - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS BEITBRIDGE - 2024$Company Information",
    },
    "Bindura": {
        "db": "BINDURA-2019", "ip": "10.10.78.2",
        "posted_table": "NORICH SALES BINDURA - 2019$Posted POS Document",
        "fiscal_table": "NORICH SALES BINDURA - 2019$Fiscal Day Entry",
        "company_table": "NORICH SALES BINDURA - 2019$Company Information",
    },
    "Bradburn": {
        "db": "BB-2019", "ip": "10.10.102.2",
        "posted_table": "N RICHARDS - BRADBURN 2021$Posted POS Document",
        "fiscal_table": "N RICHARDS - BRADBURN 2021$Fiscal Day Entry",
        "company_table": "N RICHARDS - BRADBURN 2021$Company Information",
    },
    "Bulawayo": {
        "db": "BYO-2019", "ip": "10.10.119.2",
        "posted_table": "NORICH SALES BULAWAYO - 2019$Posted POS Document",
        "fiscal_table": "NORICH SALES BULAWAYO - 2019$Fiscal Day Entry",
        "company_table": "NORICH SALES BULAWAYO - 2019$Company Information",
    },
    "Checheche": {
        "db": "Checheche-2024", "ip": "10.10.84.2",
        "posted_table": "N RICHARDS CHECHECHE WS - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS CHECHECHE WS - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS CHECHECHE WS - 2024$Company Information",
    },
    "Chinhoyi": {
        "db": "Chinhoyi-2019", "ip": "10.10.233.2",
        "posted_table": "NORICH SALES CHINHOYI - 2019$Posted POS Document",
        "fiscal_table": "NORICH SALES CHINHOYI - 2019$Fiscal Day Entry",
        "company_table": "NORICH SALES CHINHOYI - 2019$Company Information",
    },
    "Chipinge Hardware": {
        "db": "CHPHW-2019", "ip": "10.10.58.2",
        "posted_table": "N RICHARDS CHIPINGE HW - 2019$Posted POS Document",
        "fiscal_table": "N RICHARDS CHIPINGE HW - 2019$Fiscal Day Entry",
        "company_table": "N RICHARDS CHIPINGE HW - 2019$Company Information",
    },
    "Chipinge Wholesale": {
        "db": "CHWS-2024", "ip": "10.10.101.2",
        "posted_table": "N RICHARDS CHIPINGE WS - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS CHIPINGE WS - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS CHIPINGE WS - 2024$Company Information",
    },
    "Chiredzi Cash & Carry": {
        "db": "CZICC-2024", "ip": "10.10.27.2",
        "posted_table": "N RICHARDS CZI CASH & CARRY-24$Posted POS Document",
        "fiscal_table": "N RICHARDS CZI CASH & CARRY-24$Fiscal Day Entry",
        "company_table": "N RICHARDS CZI CASH & CARRY-24$Company Information",
    },
    "Chiredzi Hardware": {
        "db": "CHZHW", "ip": "10.10.141.2",
        "posted_table": "N RICHARDS CHIREDZI HARDWARE$Posted POS Document",
        "fiscal_table": "N RICHARDS CHIREDZI HARDWARE$Fiscal Day Entry",
        "company_table": "N RICHARDS CHIREDZI HARDWARE$Company Information",
    },
    "Chiredzi Wholesale": {
        "db": "CZIWS-2024", "ip": "10.10.33.2",
        "posted_table": "N RICHARDS CHIREDZI WS - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS CHIREDZI WS - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS CHIREDZI WS - 2024$Company Information",
    },
    "Chivhu": {
        "db": "CHIVHU-2019", "ip": "10.10.188.2",
        "posted_table": "BALMAIN STORES CHIVHU - 2019$Posted POS Document",
        "fiscal_table": "BALMAIN STORES CHIVHU - 2019$Fiscal Day Entry",
        "company_table": "BALMAIN STORES CHIVHU - 2019$Company Information",
    },
    "Chivi": {
        "db": "Chivi-2019", "ip": "10.10.230.2",
        "posted_table": "N RICHARDS CHIVI - 2019$Posted POS Document",
        "fiscal_table": "N RICHARDS CHIVI - 2019$Fiscal Day Entry",
        "company_table": "N RICHARDS CHIVI - 2019$Company Information",
    },
    "Gokwe": {
        "db": "Gokwe-2019", "ip": "10.10.205.2",
        "posted_table": "BALMAIN STORES GOKWE - 2019$Posted POS Document",
        "fiscal_table": "BALMAIN STORES GOKWE - 2019$Fiscal Day Entry",
        "company_table": "BALMAIN STORES GOKWE - 2019$Company Information",
    },
    "Graniteside": {
        "db": "GSIDE-2019", "ip": "10.10.117.2",
        "posted_table": "N RICHARDS GRANITESIDE - 2019$Posted POS Document",
        "fiscal_table": "N RICHARDS GRANITESIDE - 2019$Fiscal Day Entry",
        "company_table": "N RICHARDS GRANITESIDE - 2019$Company Information",
    },
    "Gweru": {
        "db": "GWERU-2019", "ip": "10.10.214.2",
        "posted_table": "BALMAIN STORES GWERU - 2019$Posted POS Document",
        "fiscal_table": "BALMAIN STORES GWERU - 2019$Fiscal Day Entry",
        "company_table": "BALMAIN STORES GWERU - 2019$Company Information",
    },
    "Hurudza": {
        "db": "MSV-HURUDZA", "ip": "10.10.234.2",
        "posted_table": "N Richards Msv Hurudza Centre$Posted POS Document",
        "fiscal_table": "N Richards Msv Hurudza Centre$Fiscal Day Entry",
        "company_table": "N Richards Msv Hurudza Centre$Company Information",
    },
    "Jerera": {
        "db": "JERERA-2024", "ip": "10.10.121.2",
        "posted_table": "N RICHARDS JERERA - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS JERERA - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS JERERA - 2024$Company Information",
    },
    "Kadoma": {
        "db": "Kadoma-2019", "ip": "10.10.182.2",
        "posted_table": "N RICHARDS KADOMA - 2019$Posted POS Document",
        "fiscal_table": "N RICHARDS KADOMA - 2019$Fiscal Day Entry",
        "company_table": "N RICHARDS KADOMA - 2019$Company Information",
    },
    "Karoi": {
        "db": "Karoi", "ip": "10.10.116.2",
        "posted_table": "Norich Sales - Karoi$Posted POS Document",
        "fiscal_table": "Norich Sales - Karoi$Fiscal Day Entry",
        "company_table": "Norich Sales - Karoi$Company Information",
    },
    "Kwekwe": {
        "db": "KWEKWEWS", "ip": "10.10.39.2",
        "posted_table": "BALMAIN STORES - KWEKWE W_SALE$Posted POS Document",
        "fiscal_table": "BALMAIN STORES - KWEKWE W_SALE$Fiscal Day Entry",
        "company_table": "BALMAIN STORES - KWEKWE W_SALE$Company Information",
    },
    "Marondera": {
        "db": "Marond-2024", "ip": "10.10.160.2",
        "posted_table": "Norich Sales Marondera - 2024$Posted POS Document",
        "fiscal_table": "Norich Sales Marondera - 2024$Fiscal Day Entry",
        "company_table": "Norich Sales Marondera - 2024$Company Information",
    },
    "Masvingo Cash and Carry": {
        "db": "CC-2024", "ip": "10.10.45.2",
        "posted_table": "N RICHARDS CASH & CARRY - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS CASH & CARRY - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS CASH & CARRY - 2024$Company Information",
    },
    "Masvingo HW": {
        "db": "MSVHW-2019", "ip": "10.10.1.5",
        "posted_table": "N Richards Masvingo HW - 2019$Posted POS Document",
        "fiscal_table": "N Richards Masvingo HW - 2019$Fiscal Day Entry",
        "company_table": "N Richards Masvingo HW - 2019$Company Information",
    },
    "Masvingo Wholesale": {
        "db": "WS-2024", "ip": "10.10.128.2",
        "posted_table": "N RICHARDS MASVINGO WS - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS MASVINGO WS - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS MASVINGO WS - 2024$Company Information",
    },
    "Mpandawana": {
        "db": "Mpan-2024", "ip": "10.10.223.2",
        "posted_table": "N RICHARDS MUPANDAWANA- 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS MUPANDAWANA- 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS MUPANDAWANA- 2024$Company Information",
    },
    "Nyika": {
        "db": "NYIKA-2024", "ip": "10.10.235.2",
        "posted_table": "N RICHARDS NYIKA WS - 2024$Posted POS Document",
        "fiscal_table": "N RICHARDS NYIKA WS - 2024$Fiscal Day Entry",
        "company_table": "N RICHARDS NYIKA WS - 2024$Company Information",
    },
    "Rusape": {
        "db": "Rusape-2022", "ip": "10.10.20.2",
        "posted_table": "NORICH SALES RUSAPE - 2019$Posted POS Document",
        "fiscal_table": "NORICH SALES RUSAPE - 2019$Fiscal Day Entry",
        "company_table": "NORICH SALES RUSAPE - 2019$Company Information",
    },
    "Zvishavane": {
        "db": "ZVISH-2019", "ip": "10.10.157.2",
        "posted_table": "N Richards Zvishavane - 2019$Posted POS Document",
        "fiscal_table": "N Richards Zvishavane - 2019$Fiscal Day Entry",
        "company_table": "N Richards Zvishavane - 2019$Company Information",
    },
}

class FDMSGuardApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"{APP_NAME} {APP_VERSION}")
        self.root.geometry("780x840")
        self.root.minsize(780, 840)
        self.root.resizable(False, False)
        self.root.configure(bg=C_BG)

        try:
            self.root.iconbitmap("fdms.ico")
        except Exception:
            pass

        self.running     = False
        self.paused      = False
        self.output_file = ""
        self._start_time = 0
        self._timer_job  = None
        self._pause_time = 0

        self.lock = threading.Lock()
        self.processed_count = 0
        self.valid_count     = 0
        self.invalid_count   = 0

        self.var_total   = tk.IntVar(value=0)
        self.var_valid   = tk.IntVar(value=0)
        self.var_invalid = tk.IntVar(value=0)

        self._build_ui()

    def _build_ui(self):
        topbar = tk.Frame(self.root, bg=C_PANEL, height=72)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)

        shield_canvas = tk.Canvas(topbar, width=40, height=40, bg=C_PANEL, highlightthickness=0)
        shield_canvas.place(x=18, y=16)
        pts = [20,2, 38,10, 38,28, 20,38, 2,28, 2,10]
        shield_canvas.create_polygon(pts, fill=C_ACCENT, outline="", smooth=False)
        shield_canvas.create_text(20, 20, text="🛡", font=("Segoe UI", 14), fill="white", anchor="center")

        tk.Label(topbar, text=APP_NAME, font=F_TITLE, bg=C_PANEL, fg=C_LIGHT).place(x=70, y=14)
        tk.Label(topbar, text=f"{APP_VERSION}   ·   ZIMRA Direct SQL Validator", font=F_SUB, bg=C_PANEL, fg=C_MUTED).place(x=71, y=44)

        badge_frame = tk.Frame(topbar, bg=C_ACCENT, padx=10, pady=4)
        badge_frame.place(relx=1.0, x=-18, rely=0.5, anchor="e")
        tk.Label(badge_frame, text="ZEROBUG INC", font=F_BADGE, bg=C_ACCENT, fg=C_LIGHT).pack()

        tk.Frame(self.root, bg=C_BORDER, height=1).pack(fill="x", side="top")

        config_wrap = tk.Frame(self.root, bg=C_SURFACE, highlightbackground=C_BORDER, highlightthickness=1)
        config_wrap.pack(fill="x", side="top", padx=20, pady=(20, 10))

        self.var_branch     = tk.StringVar(value="") 
        self.ent_fiscal_day = tk.StringVar(value="")
        self.ent_user       = tk.StringVar(value="")
        self.ent_pass       = tk.StringVar(value="")

        pad_x, pad_y = 12, 10
        
        # Row 0: Branch Selection
        tk.Label(config_wrap, text="Select Branch:", bg=C_SURFACE, fg=C_ACCENT, font=F_BOLD).grid(row=0, column=0, padx=pad_x, pady=pad_y, sticky="e")
        sorted_branches = sorted(list(BRANCH_CONFIG.keys()))
        branch_cb = ttk.Combobox(config_wrap, textvariable=self.var_branch, values=sorted_branches, state="readonly", width=42, font=F_BODY)
        branch_cb.grid(row=0, column=1, columnspan=3, padx=pad_x, pady=pad_y, sticky="w")
        
        # Row 1: Fiscal Day
        tk.Label(config_wrap, text="Fiscal Day No:", bg=C_SURFACE, fg=C_SUBTEXT, font=F_BODY).grid(row=1, column=0, padx=pad_x, pady=(0, pad_y), sticky="e")
        tk.Entry(config_wrap, textvariable=self.ent_fiscal_day, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, font=F_BODY, width=18, relief="solid", bd=1).grid(row=1, column=1, padx=pad_x, pady=(0, pad_y), sticky="w")
        
        # Row 2: Database Credentials
        tk.Label(config_wrap, text="DB User:", bg=C_SURFACE, fg=C_SUBTEXT, font=F_BODY).grid(row=2, column=0, padx=pad_x, pady=(0, pad_y), sticky="e")
        tk.Entry(config_wrap, textvariable=self.ent_user, bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, font=F_BODY, width=18, relief="solid", bd=1).grid(row=2, column=1, padx=pad_x, pady=(0, pad_y), sticky="w")

        tk.Label(config_wrap, text="DB Pass:", bg=C_SURFACE, fg=C_SUBTEXT, font=F_BODY).grid(row=2, column=2, padx=pad_x, pady=(0, pad_y), sticky="e")
        tk.Entry(config_wrap, textvariable=self.ent_pass, show="*", bg=C_BG, fg=C_TEXT, insertbackground=C_TEXT, font=F_BODY, width=15, relief="solid", bd=1).grid(row=2, column=3, padx=pad_x, pady=(0, pad_y), sticky="w")

        cards_wrap = tk.Frame(self.root, bg=C_BG, height=140)
        cards_wrap.pack(fill="x", side="top", padx=20)
        cards_wrap.pack_propagate(False)

        cards_inner = tk.Frame(cards_wrap, bg=C_BG)
        cards_inner.place(relx=0.5, rely=0.5, anchor="center", relwidth=1.0, height=130)
        cards_inner.pack_propagate(False)

        for col, (label, var, color, icon) in enumerate([
            ("Total Scanned", self.var_total,   C_ACCENT,  "⊚"),
            ("Valid Invoices",self.var_valid,   C_SUCCESS, "✓"),
            ("Invalid Items", self.var_invalid, C_DANGER,  "✗"),
        ]):
            cards_inner.columnconfigure(col, weight=1)
            self._stat_card(cards_inner, label, var, color, col, icon)

        status_bar = tk.Frame(self.root, bg=C_SURFACE, highlightbackground=C_BORDER, highlightthickness=1, height=48)
        status_bar.pack(fill="x", side="top", padx=20, pady=(10, 0))
        status_bar.pack_propagate(False)

        inner = tk.Frame(status_bar, bg=C_SURFACE)
        inner.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.dot = tk.Label(inner, text="●", font=("Segoe UI", 12), bg=C_SURFACE, fg=C_SUCCESS)
        self.dot.place(x=14, rely=0.5, anchor="w")

        self.lbl_status = tk.Label(inner, text="System ready — Select Branch, configure DB, and click Fetch & Scan.", font=F_BODY, bg=C_SURFACE, fg=C_SUBTEXT)
        self.lbl_status.place(x=38, rely=0.5, anchor="w")

        tk.Label(inner, text="Elapsed", font=F_SUB, bg=C_SURFACE, fg=C_MUTED).place(relx=1.0, x=-80, rely=0.5, anchor="w")
        self.lbl_timer = tk.Label(inner, text="00:00", font=F_MONO, bg=C_SURFACE, fg=C_TEXT)
        self.lbl_timer.place(relx=1.0, x=-14, rely=0.5, anchor="e")

        prog_wrap = tk.Frame(self.root, bg=C_BG, height=30)
        prog_wrap.pack(fill="x", side="top", padx=20, pady=(10, 0))
        prog_wrap.pack_propagate(False)

        self.lbl_pct = tk.Label(prog_wrap, text="0%", font=("Segoe UI", 10, "bold"), bg=C_BG, fg=C_ACCENT, width=5)
        self.lbl_pct.pack(side="right", padx=(6, 0))

        style = ttk.Style()
        style.theme_use("default")
        style.configure("App.Horizontal.TProgressbar", troughcolor=C_SURFACE, background=C_ACCENT, thickness=8, borderwidth=0)
        self.progress = ttk.Progressbar(prog_wrap, orient="horizontal", mode="determinate", style="App.Horizontal.TProgressbar")
        self.progress.pack(fill="x", side="left", expand=True)

        tk.Frame(self.root, bg=C_BORDER, height=1).pack(fill="x", side="bottom")
        
        action_bar = tk.Frame(self.root, bg=C_PANEL, height=80)
        action_bar.pack(fill="x", side="bottom")
        action_bar.pack_propagate(False)
        
        btn_frame = tk.Frame(action_bar, bg=C_PANEL)
        btn_frame.place(relx=0.5, rely=0.5, anchor="center")

        self.btn_start = tk.Button(
            btn_frame, text=" 🔗 FETCH & SCAN ", command=self.start_process,
            bg=C_ACCENT, fg=C_LIGHT, font=("Segoe UI", 12, "bold"), relief="flat", cursor="hand2", padx=28, pady=10, bd=0
        )
        self.btn_start.grid(row=0, column=0, padx=12)

        self.btn_pause = tk.Button(
            btn_frame, text=" ⏸ PAUSE ", command=self.toggle_pause,
            bg=C_SURFACE, fg=C_SUBTEXT, font=F_BTN, relief="flat", cursor="hand2", padx=24, pady=10, bd=0, state="disabled"
        )
        self.btn_pause.grid(row=0, column=1, padx=12)

        self.btn_abort = tk.Button(
            btn_frame, text=" ⏹ ABORT ", command=self.abort_process,
            bg=C_SURFACE, fg=C_SUBTEXT, font=F_BTN, relief="flat", cursor="hand2", padx=24, pady=10, bd=0, state="disabled"
        )
        self.btn_abort.grid(row=0, column=2, padx=12)

        log_wrap = tk.Frame(self.root, bg=C_SURFACE, highlightbackground=C_BORDER, highlightthickness=1)
        log_wrap.pack(fill="both", expand=True, side="top", padx=20, pady=(5, 20))

        log_hdr = tk.Frame(log_wrap, bg=C_SURFACE)
        log_hdr.pack(fill="x", padx=15, pady=(10, 2))
        tk.Label(log_hdr, text="Activity Log", font=F_BOLD, bg=C_SURFACE, fg=C_TEXT).pack(side="left")

        tk.Frame(log_wrap, bg=C_BORDER, height=1).pack(fill="x", padx=15)

        self.log_text = tk.Text(log_wrap, bg=C_BG, fg=C_SUBTEXT, font=F_MONO, relief="flat", state="disabled", wrap="word", padx=15, pady=10)
        sb = tk.Scrollbar(log_wrap, command=self.log_text.yview, bg=C_SURFACE, troughcolor=C_BG, highlightthickness=0)
        self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=4, padx=(0, 4))
        self.log_text.pack(fill="both", expand=True, padx=(0, 0), pady=(4, 8))

    def _stat_card(self, parent, label, var, color, col, icon):
        pad_left = 0 if col == 0 else 12
        card = tk.Frame(parent, bg=C_SURFACE, highlightbackground=C_BORDER, highlightthickness=1)
        card.grid(row=0, column=col, sticky="nsew", padx=(pad_left, 0), pady=0)
        
        top_row = tk.Frame(card, bg=C_SURFACE)
        top_row.pack(fill="x", padx=15, pady=(15, 0))
        
        tk.Label(top_row, text=label, font=F_STATL, bg=C_SURFACE, fg=C_SUBTEXT).pack(side="left")
        
        icon_bg = tk.Frame(top_row, bg=color, width=24, height=24, relief="flat")
        icon_bg.pack(side="right")
        icon_bg.pack_propagate(False)
        tk.Label(icon_bg, text=icon, font=("Segoe UI", 12, "bold"), bg=color, fg=C_LIGHT).place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(card, textvariable=var, font=F_STAT, bg=C_SURFACE, fg=C_TEXT, anchor="w").pack(fill="x", padx=12, pady=(0, 15), expand=True)

    def _log(self, msg, tag="info"):
        colour = {"info": C_SUBTEXT, "ok": C_SUCCESS, "err": C_DANGER, "warn": C_WARN}.get(tag, C_SUBTEXT)
        ts   = time.strftime("%H:%M:%S")
        line = f"[{ts}]  {msg}\n"
        self.log_text.configure(state="normal")
        self.log_text.tag_configure(tag, foreground=colour)
        self.log_text.insert("end", line, tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _tick(self):
        if not self.running: return
        if not self.paused:
            e  = int(time.time() - self._start_time - self._pause_time)
            mm, ss = divmod(e, 60)
            self.lbl_timer.config(text=f"{mm:02d}:{ss:02d}")
        self._timer_job = self.root.after(1000, self._tick)

    def toggle_pause(self):
        if not self.running: return
        self.paused = not self.paused
        if self.paused:
            self.btn_pause.config(text=" ▶ RESUME ", bg=C_SUCCESS, fg=C_LIGHT)
            self._set_status("Paused...")
            self.dot.config(fg=C_WARN)
            self._pause_start = time.time()
            self._log("Scan paused.", "warn")
        else:
            self.btn_pause.config(text=" ⏸ PAUSE ", bg=C_WARN, fg=C_LIGHT)
            self._set_status("Scanning...")
            self.dot.config(fg=C_ACCENT)
            self._pause_time += (time.time() - self._pause_start)
            self._log("Scan resumed.", "info")

    def abort_process(self):
        if not self.running: return
        if messagebox.askyesno("Abort", "Are you sure you want to stop the scan?"):
            self.running = False
            self.paused = False
            self._set_status("Aborting active scan...")
            self.btn_abort.config(state="disabled")
            self.btn_pause.config(state="disabled")

    def start_process(self):
        branch = self.var_branch.get().strip()
        usr = self.ent_user.get().strip()
        pwd = self.ent_pass.get().strip()
        f_day = self.ent_fiscal_day.get().strip()
        
        if not branch or not usr or not pwd or not f_day:
            messagebox.showwarning("Missing Info", "Please ensure Branch, Credentials, and Fiscal Day are filled out.")
            return
        
        desktop = os.path.join(os.path.join(os.environ['USERPROFILE']), 'Desktop')
        report_dir = os.path.join(desktop, "FDMS_Reports")
        os.makedirs(report_dir, exist_ok=True)
        filename = f"ZIMRA_Audit_{branch}_Day_{f_day}.xlsx"
        self.output_file = os.path.join(report_dir, filename)

        self.processed_count = 0
        self.valid_count     = 0
        self.invalid_count   = 0

        self.var_total.set(0); self.var_valid.set(0); self.var_invalid.set(0)
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        self.running = True
        self.paused = False
        self._pause_time = 0
        self._start_time = time.time()
        
        self.btn_start.config(state="disabled", text=" ⏳ SCANNING… ", bg=C_BORDER, fg=C_SUBTEXT)
        self.btn_pause.config(state="normal", bg=C_WARN, fg=C_LIGHT, text=" ⏸ PAUSE ")
        self.btn_abort.config(state="normal", bg=C_DANGER, fg=C_LIGHT)
        self.dot.config(fg=C_WARN)
        
        self._tick()
        threading.Thread(target=self.run_validation, daemon=True).start()

    def check_single_url(self, session, raw_url, total):
        while self.paused and self.running:
            time.sleep(0.2)

        if not self.running:
            return None

        url_str = str(raw_url).strip()
        if not url_str.startswith("http"):
            if url_str.startswith("fdms.zimra"):
                url_target = "https://" + url_str
            else:
                url_target = "https://fdms.zimra.co.zw/" + url_str
        else:
            url_target = url_str
        url_target = url_target.replace("http://", "https://")

        hash_code = url_target.rstrip('/').split('/')[-1]

        status, detail = "FAIL", "Invalid/Unverified"
        doc_type = "INVOICE"  # Default assumption
        is_valid = False

        try:
            # 1. Fetch the data
            check_url = f"https://fdms.zimra.co.zw/Receipt/VerifyReceipt?code={hash_code}"
            resp = session.get(check_url, timeout=10, allow_redirects=True)
            text_raw = resp.text
            
            # If the direct API doesn't seem to contain ZIMRA text, fall back to the original URL
            if "VALID" not in text_raw.upper() and "INVOICE" not in text_raw.upper():
                resp = session.get(url_target, timeout=10, allow_redirects=True)
                text_raw = resp.text

            text_upper = text_raw.upper()

            # --- DOCUMENT CLASSIFIER ---
            if "CREDIT NOTE" in text_upper or "DEBIT NOTE" in text_upper:
                doc_type = "NOTE"

            # 2. Check for PASS
            if "INVOICE IS VALID" in text_upper or ("VALID" in text_upper and "NOT VALID" not in text_upper and "ERRORS" not in text_upper):
                status, detail = "PASS", "Verified"
                is_valid = True
                
            # 3. Check for NOT FOUND
            elif "NOT FOUND" in text_upper:
                status, detail = "FAIL", "Not Found"
                
            # 4. Check for FAIL & SCRAPE RED TEXT
            elif "NOT VALID" in text_upper or "VALIDATION ERRORS" in text_upper or "ERRORS" in text_upper:
                status, detail = "FAIL", "Validation Error"
                
                try:
                    # Strip away hidden scripts/styles that mess up the text
                    html_clean = re.sub(r'<script[^>]*>.*?</script>', '', text_raw, flags=re.IGNORECASE | re.DOTALL)
                    html_clean = re.sub(r'<style[^>]*>.*?</style>', '', html_clean, flags=re.IGNORECASE | re.DOTALL)
                    clean_text = re.sub(r'<[^>]+>', '\n', html_clean)
                    
                    lines = [line.strip() for line in clean_text.split('\n') if line.strip()]
                    raw_clean = '\n'.join(lines)
                    upper_clean = raw_clean.upper()
                    
                    if "VALIDATION ERRORS" in upper_clean:
                        start_idx = upper_clean.find("VALIDATION ERRORS")
                        
                        # Find the bottom of our sandwich
                        e1 = upper_clean.find("REVIEW INVOICE", start_idx)
                        e2 = upper_clean.find("SUBMIT A COMPLAINT", start_idx)
                        
                        valid_ends = [e for e in (e1, e2) if e > start_idx]
                        end_idx = min(valid_ends) if valid_ends else -1
                        
                        if end_idx != -1:
                            # Extract the exact red text!
                            extracted = raw_clean[start_idx + len("VALIDATION ERRORS") : end_idx].strip()
                            if extracted:
                                detail = extracted
                        else:
                            # Absolute fallback if buttons change
                            for i, ln in enumerate(lines):
                                if "VALIDATION ERRORS" in ln.upper() and i+1 < len(lines):
                                    detail = lines[i+1].strip()
                                    break
                except Exception:
                    pass # If scraping fails, it safely stays as "Validation Error"

        except Exception as ex:
            status, detail = "ERROR", str(ex)

        # 5. UI Updates
        with self.lock:
            self.processed_count += 1
            if is_valid:
                self.valid_count += 1
                tag, prefix = "ok", "✓  VALID   — "
            else:
                self.invalid_count += 1
                tag, prefix = "err", "✗  INVALID — "

            cur_p = self.processed_count
            cur_v = self.valid_count
            cur_iv = self.invalid_count

        pct = int((cur_p / total) * 100)
        self.root.after(0, lambda: self.progress.config(value=cur_p))
        self.root.after(0, lambda: self.lbl_pct.config(text=f"{pct}%"))
        self.root.after(0, lambda: self.var_valid.set(cur_v))
        self.root.after(0, lambda: self.var_invalid.set(cur_iv))
        self.root.after(0, lambda: self._set_status(f"Scanning {cur_p} of {total}…"))
        self.root.after(0, lambda: self._log(f"{prefix}{url_target[:65]}", tag))

        # Include Document Type in the returned data
        return {"URL": url_target, "Status": status, "Detail": detail, "Type": doc_type}

    def _sanitize_error(self, err_str, pwd):
        if pwd and pwd in err_str:
            return err_str.replace(pwd, "********")
        return err_str

    def run_validation(self):
        self._set_status("Loading dependencies…")
        try:
            import pandas as pd
            import pyodbc
            import xlsxwriter
        except ImportError as e:
            self.root.after(0, lambda: messagebox.showerror("Missing Component", f"Missing library: {e}"))
            self._reset_ui("Library missing.")
            return

        branch = self.var_branch.get().strip()
        usr   = self.ent_user.get().strip()
        pwd   = self.ent_pass.get().strip()
        f_day = self.ent_fiscal_day.get().strip()
        
        # Grab IP directly from dict, bypassing the UI
        ip    = BRANCH_CONFIG[branch]["ip"]
        db    = BRANCH_CONFIG[branch]["db"]
        table = BRANCH_CONFIG[branch]["posted_table"]

        self._set_status("Connecting to SQL server…")
        self._log(f"Querying [{db}] for Fiscal Day {f_day}...")
        
        try:
            conn_str = f"DRIVER={{SQL Server}};SERVER={ip};DATABASE={db};UID={usr};PWD={pwd}"
            conn = pyodbc.connect(conn_str, timeout=15)
            
            query = f"""
                SELECT [FDMS QR Code] AS url 
                FROM [{table}] 
                WHERE [FDMS Fiscal Day No_] = '{f_day}'
                  AND [FDMS QR Code] IS NOT NULL
                  AND CAST([FDMS QR Code] AS NVARCHAR(MAX)) != ''
            """
            df = pd.read_sql(query, conn)
            conn.close()
            
            total = len(df)
            if total == 0:
                raise ValueError(f"No valid QR Codes found in DB for Fiscal Day: {f_day}")
            
            self.var_total.set(total)
            self.progress["maximum"] = total
            self._log(f"Database query successful — {total} URLs found.", "ok")

        except Exception as e:
            clean_err = self._sanitize_error(str(e), pwd)
            # Remove any exposed IP from the error message payload if it appears
            clean_err = clean_err.replace(ip, "[HIDDEN_SERVER_IP]")
            self.root.after(0, lambda err=clean_err: messagebox.showerror("SQL Error", f"Failed to fetch data:\n\n{err}"))
            self._reset_ui("Database connection failed.")
            return

        self._set_status("Spawning high-speed workers...")
        self._log("Parallel network pool initialized.", "ok")

        results = []
        session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=30, pool_maxsize=30)
        session.mount('https://', adapter)
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        })

        max_workers = 25
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(self.check_single_url, session, row["url"], total)
                for _, row in df.iterrows()
            ]

            for future in as_completed(futures):
                res = future.result()
                if res is not None:
                    results.append(res)

        self._log("Scan process complete.", "info")
        self._save_report(pd, results)

    def _save_report(self, pd, results):
        if not results:
            self._reset_ui("No data to save.")
            return

        self._set_status("Writing report…")
        df = pd.DataFrame(results)

        # 1. Separate out Notes
        notes_df = df[df["Type"] == "NOTE"].copy()
        if not notes_df.empty:
            notes_df = notes_df[["URL", "Status", "Detail"]].rename(columns={"Detail": "Note Status / Error"})

        # 2. Filter Invalid Invoices (Type must be INVOICE and Status != PASS)
        invalid_df = df[(df["Type"] == "INVOICE") & (df["Status"] != "PASS")].copy()
        if not invalid_df.empty:
            invalid_df = invalid_df[["URL", "Status", "Detail"]].rename(columns={"Detail": "Specific Error Description"})

        # 3. Filter Valid Invoices (Type must be INVOICE and Status == PASS)
        valid_df = df[(df["Type"] == "INVOICE") & (df["Status"] == "PASS")].copy()
        if not valid_df.empty:
            valid_df = valid_df[["URL", "Status", "Detail"]].rename(columns={"Detail": "Status Detail"})

        try:
            with pd.ExcelWriter(self.output_file, engine="xlsxwriter") as w:
                wb = w.book
                url_fmt = wb.add_format({"font_color": "#2F81F7", "underline": True, "font_name": "Segoe UI", "font_size": 9})
                red_fmt = wb.add_format({"font_color": "#E54D4D", "font_name": "Segoe UI", "font_size": 9})
                grn_fmt = wb.add_format({"font_color": "#22A860", "font_name": "Segoe UI", "font_size": 9})
                warn_fmt = wb.add_format({"font_color": "#F3A736", "font_name": "Segoe UI", "font_size": 9})

                # TAB 1: INVALID INVOICES
                invalid_df.to_excel(w, sheet_name="INVALID_INVOICES", index=False)
                si = w.sheets["INVALID_INVOICES"]
                si.set_tab_color("#E54D4D")
                si.set_column("A:A", 60, url_fmt)
                si.set_column("B:C", 60, red_fmt)

                # TAB 2: VALID INVOICES
                valid_df.to_excel(w, sheet_name="VALID_INVOICES", index=False)
                sv = w.sheets["VALID_INVOICES"]
                sv.set_tab_color("#22A860")
                sv.set_column("A:A", 60, url_fmt)
                sv.set_column("B:C", 60, grn_fmt)

                # TAB 3: CREDIT & DEBIT NOTES
                notes_df.to_excel(w, sheet_name="CREDIT_DEBIT_NOTES", index=False)
                sn = w.sheets["CREDIT_DEBIT_NOTES"]
                sn.set_tab_color("#F3A736")
                sn.set_column("A:A", 60, url_fmt)
                sn.set_column("B:C", 60) # Leave standard formatting or apply colors as needed

            self._log(f"Report saved → Desktop/FDMS_Reports", "ok")
        except Exception as ex:
            self._reset_ui("Save failed.")
            return

        v, iv = self.var_valid.get(), self.var_invalid.get()
        self.root.after(0, lambda: self._show_done(v, iv))

    def _set_status(self, text):
        self.root.after(0, lambda: self.lbl_status.config(text=text))

    def _show_done(self, pass_c, fail_c):
        if self._timer_job: self.root.after_cancel(self._timer_job)
        self.dot.config(fg=C_SUCCESS)
        self._reset_ui("Scan complete.")
        self.lbl_pct.config(text="100%")
        self.progress["value"] = self.progress["maximum"]
        
        self.ent_fiscal_day.set("")
        self.ent_user.set("")
        self.ent_pass.set("")
        
        msg = f"Scan complete!\n\n  ✅  Valid: {pass_c}\n  ❌  Invalid: {fail_c}\n\nReport saved to your Desktop.\nOpen it now?"
        if messagebox.askyesno("Done", msg):
            if sys.platform == "win32": os.startfile(self.output_file)

    def _reset_ui(self, status="Ready."):
        self.running = False
        self.paused = False
        if self._timer_job: self.root.after_cancel(self._timer_job)
        
        self.btn_start.config(state="normal", text=" 🔗 FETCH & SCAN ", bg=C_ACCENT, fg=C_LIGHT)
        self.btn_pause.config(state="disabled", text=" ⏸ PAUSE ", bg=C_SURFACE, fg=C_SUBTEXT)
        self.btn_abort.config(state="disabled", text=" ⏹ ABORT ", bg=C_SURFACE, fg=C_SUBTEXT)
        
        self.root.after(0, lambda: self.lbl_status.config(text=status))
        self.root.after(0, lambda: self.dot.config(fg=C_SUCCESS))

if __name__ == "__main__":
    root = tk.Tk()
    app  = FDMSGuardApp(root)
    root.mainloop()


# ###
# #    @echo off
# echo Building FDMS InvoiceGuard EXE...

# :: Clean up old build folders if they exist
# rmdir /s /q build
# rmdir /s /q dist

# :: Run PyInstaller with the required flags
# pyinstaller --noconfirm --onedir --windowed --icon "fdms.ico" --name "FDMS_InvoiceGuard" --hidden-import pandas --hidden-import pyodbc --hidden-import xlsxwriter --hidden-import requests  "fdms_guard_v3.3.py"

# echo.
# echo Build complete! Check the "dist\FDMS_InvoiceGuard" folder for your application.
# pause//
# ###
