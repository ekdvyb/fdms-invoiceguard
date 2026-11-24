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

out, notes = {}, []
for name in sorted(cfg):
    c = cfg[name]
    fiscal = c["table"].replace("$Posted POS Document", "$Fiscal Day Entry")
    posted = c["table"]
    alts = []
    t = txt_tables.get(name)
    if t and t != fiscal:
        alts.append(t); notes.append(f"{name}: fiscal table differs  py-derived='{fiscal}'  txt='{t}'")
    # Your corrected config files use CHINGE in the table names for both
    # Chipinge branches. Make that spelling primary; keep CHIPINGE as a fallback.
    if name in ("Chipinge Hardware", "Chipinge Wholesale") and t:
        old_prefix = fiscal.rsplit("$", 1)[0]
        new_prefix = t.rsplit("$", 1)[0]
        if new_prefix != old_prefix:
            alts = [a for a in alts if a != t] + [fiscal]
            fiscal = t
            posted = new_prefix + "$Posted POS Document"
            notes.append(f"{name}: using the CHINGE table spelling from the txt files")
    company_override = {
        "Chipinge Hardware": "N RICHARDS CHINGE HW - 2019$Company Information",
        "Chipinge Wholesale": "N RICHARDS CHINGE WS - 2024$Company Information",
    }
    company = company_override.get(name, fiscal.rsplit("$", 1)[0] + "$Company Information")
    entry = {"db": txt_db.get(name, c["db"]), "ip": c["ip"], "posted_table": posted, "fiscal_table": fiscal,
             "company_table": company}
    if name in company_override:
        entry["company_table_alts"] = [c["table"].rsplit("$", 1)[0] + "$Company Information"]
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
