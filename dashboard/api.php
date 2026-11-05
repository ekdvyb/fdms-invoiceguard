<?php
require __DIR__ . '/lib.php';
require_login_json();
$a = $_GET['action'] ?? '';
$cd = cfg()['dashboard'];

if ($a === 'overview') {
    $b = rows("SELECT * FROM branches");
    $known = array_column($b, null, 'branch');
    foreach (branch_names() as $n) if (!isset($known[$n])) $b[] = ['branch' => $n, 'current_day' => null, 'current_state' => null, 'current_recon_mode' => null, 'current_recon_state' => null, 'failed_days' => 0, 'last_pull_at' => null, 'last_ok_at' => null, 'last_error' => null, 'never' => true];
    // last 7 fiscal days per branch for the sparkline (oldest -> newest)
    $trend = [];
    foreach (rows("SELECT branch, day_no, state, recon_state, invoices FROM (SELECT f.*, ROW_NUMBER() OVER (PARTITION BY branch ORDER BY day_seq DESC) rn FROM fiscal_days f) t WHERE rn <= 7 ORDER BY branch, rn DESC") as $r)
        $trend[$r['branch']][] = ['d' => $r['day_no'], 's' => $r['state'], 'r' => $r['recon_state'],
                                  'n' => $r['invoices'] === null ? null : (int)$r['invoices']];
    $inv30 = array_column(rows("SELECT branch, SUM(invoices) s FROM fiscal_days WHERE opened_at >= (NOW() - INTERVAL 30 DAY) GROUP BY branch"), 's', 'branch');
    foreach ($b as &$r) { $r['trend'] = $trend[$r['branch']] ?? []; $r['invoices_30d'] = (int)($inv30[$r['branch']] ?? 0); }
    unset($r);
    $run = rows("SELECT * FROM pull_runs ORDER BY id DESC LIMIT 1")[0] ?? null;
    json_out(['branches' => $b, 'run' => $run, 'active' => active_run() !== null, 'now' => date('Y-m-d H:i:s'),
              'warn_hours' => (int)$cd['open_warn_hours'], 'stale_hours' => (int)$cd['stale_hours']]);
}

if ($a === 'history') {
    $br = (string)($_GET['branch'] ?? '');
    $lim = max(1, min(400, (int)($_GET['limit'] ?? 60)));
    $r = rows("SELECT day_no, state, raw_status, recon_mode, recon_state, opened_at, closed_at, invoices, fiscalised, pulled_at FROM fiscal_days WHERE branch=? ORDER BY day_seq DESC LIMIT $lim", 's', [$br]);
    $b = rows("SELECT * FROM branches WHERE branch=?", 's', [$br])[0] ?? null;
    $log = rows("SELECT ok, message, ms, at FROM pull_log WHERE branch=? ORDER BY id DESC LIMIT 8", 's', [$br]);
    json_out(['branch' => $b, 'days' => $r, 'log' => $log]);
}

if ($a === 'pull_status') {
    $run = rows("SELECT * FROM pull_runs ORDER BY id DESC LIMIT 1")[0] ?? null;
    $log = $run ? rows("SELECT branch, ok, message, at FROM pull_log WHERE run_id=? ORDER BY id DESC LIMIT 6", 'i', [(int)$run['id']]) : [];
    sweep_runs();
    json_out(['run' => $run, 'log' => $log]);
}

if ($a === 'pull_start') {
    require_post();
    if (active_run()) json_out(['error' => 'A pull is already running.'], 409);
    $in = json_decode((string)file_get_contents('php://input'), true) ?: [];
    $all = branch_names();
    $sel = array_values(array_intersect($all, (array)($in['branches'] ?? [])));
    $names = $sel ?: $all;
    $cur = db();
    $st = $cur->prepare("INSERT INTO pull_runs (started_at, heartbeat_at, status, scope, total, trigger_by) VALUES (NOW(), NOW(), 'queued', ?, ?, 'web')");
    $scope = $sel ? mb_substr(implode(',', $sel), 0, 250) : 'all';
    $tot = count($names);
    $st->bind_param('si', $scope, $tot);
    $st->execute();
    $id = (int)$cur->insert_id;
    launch_collector($id, $sel);
    json_out(['run_id' => $id, 'total' => $tot]);
}

if ($a === 'pull_cancel') {
    require_post();
    db()->query("UPDATE pull_runs SET status='cancelling' WHERE status IN ('queued','running')");
    json_out(['ok' => true]);
}

if ($a === 'export') {
    $br = $_GET['branch'] ?? '';
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="fdms_' . ($br ? preg_replace('/\W+/', '_', $br) : 'branches') . '_' . date('Ymd_His') . '.csv"');
    $o = fopen('php://output', 'w');
    if ($br) {
        fputcsv($o, ['Branch', 'Fiscal day', 'Status', 'Raw status', 'Reconciliation mode', 'Reconciliation state', 'Opened', 'Closed', 'Invoices', 'With QR']);
        foreach (rows("SELECT * FROM fiscal_days WHERE branch=? ORDER BY day_seq DESC", 's', [$br]) as $r)
            fputcsv($o, [$r['branch'], $r['day_no'], $r['state'], $r['raw_status'], $r['recon_mode'], $r['recon_state'], $r['opened_at'], $r['closed_at'], $r['invoices'], $r['fiscalised']]);
    } else {
        fputcsv($o, ['Branch', 'Current day', 'Status', 'Reconciliation mode', 'Reconciliation state', 'Opened', 'Closed', 'Invoices (current day)', 'Invoices 30d', 'Failed days', 'Oldest failed day', 'Last pulled', 'Last error']);
        foreach (rows("SELECT b.*, (SELECT COALESCE(SUM(invoices),0) FROM fiscal_days f WHERE f.branch=b.branch AND f.opened_at >= NOW() - INTERVAL 30 DAY) i30 FROM branches b ORDER BY branch") as $r)
            fputcsv($o, [$r['branch'], $r['current_day'], $r['current_state'], $r['current_recon_mode'], $r['current_recon_state'], $r['opened_at'], $r['closed_at'], $r['invoices_current'], $r['i30'], $r['failed_days'], $r['oldest_failed_day'], $r['last_pull_at'], $r['last_error']]);
    }
    exit;
}
json_out(['error' => 'Unknown action'], 404);
