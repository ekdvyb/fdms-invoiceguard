-- FDMS InvoiceGuard dashboard schema (MariaDB 10.3+ / MySQL 5.7+, as shipped with XAMPP)
CREATE TABLE IF NOT EXISTS branches (
  branch            VARCHAR(80)  NOT NULL PRIMARY KEY,
  current_day       VARCHAR(40)  NULL,
  current_day_seq   BIGINT       NULL,
  current_state     VARCHAR(12)  NULL,
  current_raw       VARCHAR(80)  NULL,
  current_recon_mode  VARCHAR(80) NULL,   -- raw Reconciliation Mode from Fiscal Day Entry
  current_recon_state VARCHAR(20) NULL,   -- AUTO | MANUAL | AUTO_FAILED | UNKNOWN
  opened_at         DATETIME     NULL,
  closed_at         DATETIME     NULL,
  invoices_current  INT          NULL,
  failed_days       INT          NOT NULL DEFAULT 0,
  oldest_failed_day VARCHAR(40)  NULL,
  last_pull_at      DATETIME     NULL,
  last_ok_at        DATETIME     NULL,
  last_error        TEXT         NULL,
  last_ms           INT          NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS fiscal_days (
  branch      VARCHAR(80) NOT NULL,
  day_no      VARCHAR(40) NOT NULL,
  day_seq     BIGINT      NOT NULL DEFAULT 0,
  state       VARCHAR(12) NOT NULL,
  raw_status  VARCHAR(80) NULL,
  recon_mode  VARCHAR(80) NULL,           -- raw Reconciliation Mode
  recon_state VARCHAR(20) NULL,           -- AUTO | MANUAL | AUTO_FAILED | UNKNOWN
  opened_at   DATETIME    NULL,
  closed_at   DATETIME    NULL,
  invoices    INT         NULL,
  fiscalised  INT         NULL,
  pulled_at   DATETIME    NOT NULL,
  PRIMARY KEY (branch, day_no),
  KEY idx_branch_seq (branch, day_seq),
  KEY idx_state (state)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS pull_runs (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  started_at    DATETIME NOT NULL,
  finished_at   DATETIME NULL,
  heartbeat_at  DATETIME NULL,
  status        VARCHAR(12) NOT NULL DEFAULT 'queued',   -- queued running done failed cancelling cancelled
  scope         VARCHAR(255) NOT NULL DEFAULT 'all',
  total         INT NOT NULL DEFAULT 0,
  done          INT NOT NULL DEFAULT 0,
  ok            INT NOT NULL DEFAULT 0,
  failed        INT NOT NULL DEFAULT 0,
  trigger_by    VARCHAR(40) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS pull_log (
  id        BIGINT AUTO_INCREMENT PRIMARY KEY,
  run_id    INT NOT NULL,
  branch    VARCHAR(80) NOT NULL,
  ok        TINYINT NOT NULL,
  message   TEXT NULL,
  ms        INT NULL,
  at        DATETIME NOT NULL,
  KEY idx_run (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
