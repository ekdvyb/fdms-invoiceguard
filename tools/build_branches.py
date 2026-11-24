"""Merge the three source lists into app/branches.json (run once; output is committed)."""
import ast, json, re, sys
from pathlib import Path
import openpyxl
A = Path("/mnt/user-data/attachments/e421371a-b593-5d62-9660-1caf931f4631")
py = (A/"35f6aeee-fdms_guard_v3_3.py").read_text()
m = re.search(r"BRANCH_CONFIG = (\{.*?\n\})", py, re.S)
cfg = ast.literal_eval(m.group(1))

# fiscal-entry txt: only trust the table names, which sometimes disagree with the py file
txt = (A/"d8789874-BRANCH_CONFIGs__on__fiscal_entry_table_.txt").read_text()
txt_tables = {}
for line in txt.splitlines():
    t = re.search(r'"([^"]*\$Fiscal Day Entry)"', line) or re.search(r'(\S[^"{}]*\$Fiscal Day Entry)', line)
    k = re.match(r'\s*"([^"]+)"', line)
    if t and k: txt_tables[k.group(1)] = t.group(1).strip()
txt_tables["Marondera"] = "Norich Sales Marondera - 2024$Fiscal Day Entry"
txt_db = {"Chipinge Hardware": "CHPHW-2019", "Chipinge Wholesale": "CHWS-2024"}  # from corrected company-info txt
# Old v3.3 config names kept as fallbacks for installs that still use them.
db_override_fallbacks = {"Chipinge Hardware": "CHPHW"}
alias = {"Chinge Hardware": "Chipinge Hardware", "Chinge Wholesale": "Chipinge Wholesale"}
txt_tables = {alias.get(k, k): v for k, v in txt_tables.items()}

ws = openpyxl.load_workbook(A/"25972fb8-Updated_NRG_Group_IP_Addresses.xlsx").active
xl = {r[0].strip().lower().replace("&","and"): r[1].strip() for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}
xl_alias = {"beitbridge":"beitbridge","masvingo hw":"masvingo hardware"}

# Verified table-name prefixes (user correction, 2026-11-24). The old spellings
# are kept only as fallbacks in case a database still uses them.
verified_prefixes = {
    "Zvishavane": ("N Richards Zvishavane - 2019", "TN Richards Zvishavane - 2019"),
    "Chipinge Hardware": ("N RICHARDS CHIPINGE HW - 2019", "N RICHARDS CHINGE HW - 2019"),
    "Chipinge Wholesale": ("N RICHARDS CHIPINGE WS - 2024", "N RICHARDS CHINGE WS - 2024"),
}

out, notes = {}, []
for name in sorted(cfg):
    c = cfg[name]
    fiscal = c["table"].replace("$Posted POS Document", "$Fiscal Day Entry")
    posted = c["table"]
    alts = []
    posted_alts = []
    t = txt_tables.get(name)
    if t and t != fiscal:
        alts.append(t); notes.append(f"{name}: fiscal table differs  py-derived='{fiscal}'  txt='{t}'")
    company_alts = []
    if name in verified_prefixes:
        prefix, old_prefix = verified_prefixes[name]
        py_fiscal_prefix = fiscal.rsplit("$", 1)[0]
        alts = [a for a in alts if a != prefix + "$Fiscal Day Entry"]
        alts += [old_prefix + "$Fiscal Day Entry", py_fiscal_prefix + "$Fiscal Day Entry"]
        alts = list(dict.fromkeys(alts))
        fiscal = prefix + "$Fiscal Day Entry"
        posted = prefix + "$Posted POS Document"
        # Keep the old posted-table names too: the submission check queries this
        # table, and a rename must never silently disable it.
        posted_alts = list(dict.fromkeys(a for a in
                          (old_prefix + "$Posted POS Document",
                           py_fiscal_prefix + "$Posted POS Document") if a != posted))
        company = prefix + "$Company Information"
        company_alts = [old_prefix + "$Company Information",
                        py_fiscal_prefix + "$Company Information"]
        company_alts = list(dict.fromkeys(a for a in company_alts if a != company))
        notes.append(f"{name}: using verified prefix '{prefix}'")
    else:
        company = fiscal.rsplit("$", 1)[0] + "$Company Information"
    entry = {"db": txt_db.get(name, c["db"]), "ip": c["ip"], "posted_table": posted, "fiscal_table": fiscal,
             "company_table": company}
    if posted_alts: entry["posted_table_alts"] = posted_alts
    if company_alts: entry["company_table_alts"] = company_alts
    if alts: entry["fiscal_table_alts"] = alts
    if name in db_override_fallbacks and c["db"] != entry["db"]:
        entry["db_alts"] = [c["db"]]
        notes.append(f"{name}: db corrected to '{entry['db']}' (old '{c['db']}' kept as fallback)")
    if name in txt_db and txt_db[name] != entry["db"]:
        db_alts = entry.setdefault("db_alts", [])
        if txt_db[name] not in db_alts: db_alts.append(txt_db[name])
        notes.append(f"{name}: db differs py='{c['db']}' txt='{txt_db[name]}'")
    key = xl_alias.get(name.lower(), name.lower().replace("&","and"))
    xip = xl.get(key)
    if xip is None: notes.append(f"{name}: not found in xlsx")
    elif xip != c["ip"]: notes.append(f"{name}: IP differs py={c['ip']} xlsx={xip}")
    out[name] = entry
Path("app/branches.json").write_text(json.dumps(out, indent=2))
print(len(out), "branches"); print("\n".join(notes))
