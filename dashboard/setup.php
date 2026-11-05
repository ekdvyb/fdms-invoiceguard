<?php
// One-time setup: creates the database + tables and tests the collector. Delete or leave locked afterwards.
require __DIR__ . '/lib.php';
$cfgFile = __DIR__ . '/config.php';
$lock = __DIR__ . '/setup.lock';
$msgs = [];
if (is_file($lock) && !isset($_GET['force'])) { http_response_code(403); exit('Setup is locked (setup.lock exists). Delete that file to run setup again.'); }
if (!is_file($cfgFile)) {
    if (@copy(__DIR__ . '/config.sample.php', $cfgFile)) $msgs[] = ['warn', 'Created config.php from the sample. Edit it (SQL login, MySQL password, python path) then reload this page.'];
    else $msgs[] = ['bad', 'Copy config.sample.php to config.php and edit it.'];
} else {
    $c = cfg();
    $m = $c['mysql'] + ['host' => '127.0.0.1', 'port' => 3306, 'user' => 'root', 'password' => '', 'database' => 'fdms_dashboard'];
    mysqli_report(MYSQLI_REPORT_OFF);
    $my = @new mysqli($m['host'], $m['user'], $m['password'], '', (int)$m['port']);
    if ($my->connect_errno) { $msgs[] = ['bad', 'MySQL connection failed: ' . $my->connect_error . ' - is MySQL started in the XAMPP control panel?']; }
    else {
        $dbn = preg_replace('/[^\w]/', '', $m['database']);
        $my->query("CREATE DATABASE IF NOT EXISTS `$dbn` CHARACTER SET utf8mb4");
        $my->select_db($dbn);
        $okAll = true;
        foreach (array_filter(array_map('trim', explode(';', preg_replace('/^\s*--.*$/m', '', file_get_contents(__DIR__ . '/schema.sql'))))) as $s)
            if (!$my->query($s)) { $okAll = false; $msgs[] = ['bad', 'Schema error: ' . $my->error]; }
        // Add columns introduced after 4.0.0 (CREATE TABLE IF NOT EXISTS does not alter existing tables)
        $upgrades = [['branches', 'current_recon_mode', 'VARCHAR(80) NULL'],
                     ['branches', 'current_recon_state', 'VARCHAR(20) NULL'],
                     ['fiscal_days', 'recon_mode', 'VARCHAR(80) NULL'],
                     ['fiscal_days', 'recon_state', 'VARCHAR(20) NULL']];
        foreach ($upgrades as [$tbl, $col, $ddl]) {
            $q = $my->query("SELECT COUNT(*) c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='" . $my->real_escape_string($tbl) . "' AND COLUMN_NAME='" . $my->real_escape_string($col) . "'");
            $has = $q && (int)$q->fetch_assoc()['c'] > 0;
            if (!$has && !$my->query("ALTER TABLE `$tbl` ADD COLUMN `$col` $ddl")) {
                $okAll = false; $msgs[] = ['bad', 'Schema upgrade error: ' . $my->error];
            }
        }
        if ($okAll) $msgs[] = ['ok', "Database '$dbn' and tables are ready."];
    }
    if (empty($c['sql']['user']) || ($c['sql']['password'] ?? '') === 'CHANGE_ME') $msgs[] = ['warn', 'Set the branch SQL login in config.php ("sql" section).'];
    $py = $c['dashboard']['python'];
    $out = @shell_exec((PHP_OS_FAMILY === 'Windows' ? '"' . $py . '"' : escapeshellarg($py)) . ' "' . __DIR__ . '/collector/collector.py" --check 2>&1');
    $j = json_decode((string)$out, true);
    if ($j) {
        $msgs[] = ['ok', 'Collector runs: Python ' . $j['python'] . ', ' . $j['branches'] . ' branches loaded.'];
        $msgs[] = isset($j['odbc_error']) ? ['bad', 'ODBC: ' . $j['odbc_error']] : ['ok', 'SQL Server ODBC driver: ' . $j['odbc_selected']];
        $msgs[] = $j['mysql'] === 'ok' ? ['ok', 'Collector can reach MySQL.'] : ['bad', 'Collector MySQL: ' . $j['mysql']];
    } else {
        $msgs[] = ['bad', 'Could not run the collector with "' . $py . '". Set the full path to python.exe in config.php (dashboard.python) and run: pip install -r collector/requirements.txt. Output: ' . htmlspecialchars((string)$out)];
    }
    if (!array_filter($msgs, fn($m) => $m[0] === 'bad' || $m[0] === 'warn') && isset($_GET['finish'])) { file_put_contents($lock, date('c')); $msgs[] = ['ok', 'Setup locked. Open index.php.']; }
}
?><!doctype html><meta charset="utf-8"><title>Setup - FDMS Dashboard</title>
<style>body{font:15px system-ui;background:#0e1116;color:#e6eaf2;max-width:720px;margin:48px auto;padding:0 20px}h1{font-size:22px}
.m{padding:12px 14px;border-radius:8px;margin:8px 0}.ok{background:#0f2a1c;color:#86efac}.warn{background:#3a2a0b;color:#fcd9a0}.bad{background:#3b1416;color:#fecaca}
a{color:#60a5fa}code{background:#1c2230;padding:2px 6px;border-radius:4px}</style>
<h1>FDMS InvoiceGuard dashboard - setup</h1>
<?php foreach ($msgs as $m) echo '<div class="m ' . $m[0] . '">' . $m[1] . '</div>'; ?>
<p><a href="setup.php">Re-run checks</a> · <a href="setup.php?finish=1">Lock setup when all green</a> · <a href="index.php">Open dashboard</a></p>
