<?php http_response_code(404); exit; ?>
{
  "mysql": { "host": "127.0.0.1", "port": 3306, "user": "root", "password": "", "database": "fdms_dashboard" },
  "sql":   { "user": "READ_ONLY_SQL_LOGIN", "password": "CHANGE_ME" },
  "dashboard": {
    "password": "",
    "python": "python",
    "days": 30,
    "workers": 4,
    "open_warn_hours": 24,
    "stale_hours": 36
  },
  "status_map": {},
  "recon_map": {},
  "columns": {}
}
