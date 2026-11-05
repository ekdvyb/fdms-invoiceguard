<?php
// FDMS InvoiceGuard dashboard - shared helpers
declare(strict_types=1);
session_start();
mb_internal_encoding('UTF-8');

function cfg(): array {
    static $c = null;
    if ($c === null) {
        $f = __DIR__ . '/config.php';   // JSON behind a PHP guard line, so it can never be downloaded as text
        $raw = is_file($f) ? (string)file_get_contents($f) : '';
        $c = json_decode(preg_replace('/^<\?php.*?\?>\s*/s', '', $raw), true) ?: [];
        $c += ['mysql' => [], 'sql' => [], 'dashboard' => []];
        $c['dashboard'] += ['password' => '', 'python' => 'python', 'days' => 30, 'workers' => 4,
                            'open_warn_hours' => 24, 'stale_hours' => 36];
    }
    return $c;
}

function db(): mysqli {
    static $m = null;
    if ($m === null) {
        mysqli_report(MYSQLI_REPORT_OFF);
        $c = cfg()['mysql'] + ['host' => '127.0.0.1', 'port' => 3306, 'user' => 'root', 'password' => '', 'database' => 'fdms_dashboard'];
        $m = @new mysqli($c['host'], $c['user'], $c['password'], $c['database'], (int)$c['port']);
        if ($m->connect_errno) { json_out(['error' => 'Database not ready. Open setup.php first. (' . $m->connect_error . ')'], 503); }
        $m->set_charset('utf8mb4');
    }
    return $m;
}

function json_out($data, int $code = 200): void {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    exit;
}

function auth_required(): bool { return (string)cfg()['dashboard']['password'] !== ''; }
function logged_in(): bool { return !auth_required() || !empty($_SESSION['ok']); }
function csrf(): string { return $_SESSION['csrf'] ??= bin2hex(random_bytes(16)); }

function check_password(string $given): bool {
    $p = (string)cfg()['dashboard']['password'];
    return str_starts_with($p, '$2y$') || str_starts_with($p, '$argon') ? password_verify($given, $p) : hash_equals($p, $given);
}

function require_login_json(): void {
    if (!logged_in()) json_out(['error' => 'Not signed in'], 401);
}
function require_post(): void {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') json_out(['error' => 'POST required'], 405);
    if (!hash_equals(csrf(), (string)($_SERVER['HTTP_X_CSRF'] ?? ''))) json_out(['error' => 'Bad CSRF token - reload the page'], 403);
}

function rows(string $sql, string $types = '', array $args = []): array {
    $st = db()->prepare($sql);
    if (!$st) json_out(['error' => db()->error], 500);
    if ($types !== '') $st->bind_param($types, ...$args);
    $st->execute();
    $res = $st->get_result();
    $out = $res ? $res->fetch_all(MYSQLI_ASSOC) : [];
    $st->close();
    return $out;
}

function branch_names(): array {
    $f = __DIR__ . '/collector/branches.json';
    $j = is_file($f) ? json_decode((string)file_get_contents($f), true) : [];
    $n = array_keys($j ?: []);
    sort($n, SORT_NATURAL | SORT_FLAG_CASE);
    return $n;
}

/** Mark runs whose collector died (no heartbeat for 10 min) as failed so the button un-sticks. */
function sweep_runs(): void {
    db()->query("UPDATE pull_runs SET status='failed', finished_at=NOW() WHERE status IN ('queued','running','cancelling') "
        . "AND COALESCE(heartbeat_at, started_at) < (NOW() - INTERVAL 10 MINUTE)");
}

function active_run(): ?array {
    sweep_runs();
    $r = rows("SELECT * FROM pull_runs WHERE status IN ('queued','running','cancelling') ORDER BY id DESC LIMIT 1");
    return $r[0] ?? null;
}

function launch_collector(int $runId, array $branches): array {
    $c = cfg()['dashboard'];
    $dir = __DIR__ . '/collector';
    @mkdir($dir . '/logs', 0775, true);
    $log = $dir . '/logs/run_' . $runId . '.log';
    $py = (string)$c['python'];
    $args = '--run-id ' . $runId . ' --trigger web';
    if ($branches) $args .= ' --branches ' . escapeshellarg(implode(',', $branches));
    if (PHP_OS_FAMILY === 'Windows') {
        $cmd = 'start "" /B "' . $py . '" "' . $dir . '\\collector.py" ' . $args . ' > "' . $log . '" 2>&1';
        pclose(popen($cmd, 'r'));
    } else {
        $cmd = 'nohup ' . escapeshellarg($py) . ' ' . escapeshellarg($dir . '/collector.py') . ' ' . $args
             . ' > ' . escapeshellarg($log) . ' 2>&1 &';
        exec($cmd);
    }
    return ['log' => $log];
}
