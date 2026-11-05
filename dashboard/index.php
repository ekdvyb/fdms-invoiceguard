<?php
require __DIR__ . '/lib.php';
$err = '';
if (isset($_GET['logout'])) { session_destroy(); header('Location: index.php'); exit; }
if (auth_required() && !logged_in() && $_SERVER['REQUEST_METHOD'] === 'POST') {
    if (check_password((string)($_POST['password'] ?? ''))) { $_SESSION['ok'] = true; session_regenerate_id(true); header('Location: index.php'); exit; }
    $err = 'Wrong password'; usleep(600000);
}
?><!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FDMS Fleet Dashboard</title>
<link rel="icon" href="assets/favicon.ico">
<link rel="stylesheet" href="assets/dashboard.css">
</head><body>
<?php if (!logged_in()): ?>
<form class="login" method="post">
  <div class="logo"></div><h1>FDMS Fleet Dashboard</h1><p>Sign in to continue</p>
  <input type="password" name="password" placeholder="Password" autofocus required>
  <?php if ($err) echo '<div class="err">' . htmlspecialchars($err) . '</div>'; ?>
  <button class="btn primary">Sign in</button>
</form>
<?php else: ?>
<meta name="csrf" content="<?= htmlspecialchars(csrf()) ?>">
<header class="top">
  <div class="brand"><div class="logo"></div><div><b>FDMS Fleet</b><small>Fiscal day monitor · ZEROBUG INC</small></div></div>
  <div class="pullbox" id="pullbox">
    <div class="pulltext" id="pulltext">Loading…</div>
    <div class="bar"><i id="pullbar"></i></div>
  </div>
  <div class="actions">
    <a class="btn" id="exportBtn" href="api.php?action=export">Export CSV</a>
    <button class="btn danger hidden" id="cancelBtn">Stop</button>
    <button class="btn primary" id="pullBtn">⟳ Pull all branches</button>
    <?php if (auth_required()): ?><a class="btn ghost" href="?logout=1">Sign out</a><?php endif; ?>
  </div>
</header>
<main>
  <section class="kpis" id="kpis"></section>
  <section class="toolbar">
    <div class="chips" id="chips"></div>
    <input id="search" type="search" placeholder="Search branch…">
  </section>
  <div class="tablewrap"><table id="grid">
    <thead><tr>
      <th data-s="branch">Branch</th><th data-s="day">Fiscal day</th><th data-s="state">Status</th>
      <th data-s="recon">Recon mode</th><th data-s="time">Opened / closed</th><th data-s="inv" class="r">Invoices</th><th>Last 7 days</th>
      <th data-s="failed" class="r">Failed days</th><th data-s="pulled">Last pulled</th><th></th>
    </tr></thead><tbody id="rows"></tbody>
  </table></div>
  <p class="foot">The page only reads the dashboard database — branches are contacted only when you press <b>Pull</b>.</p>
</main>
<aside id="drawer" class="drawer" aria-hidden="true">
  <div class="dhead"><div><h2 id="dName"></h2><div id="dSub"></div></div><button class="x" id="dClose">✕</button></div>
  <div class="dbody" id="dBody"></div>
</aside>
<div id="scrim" class="scrim"></div>
<div id="toasts"></div>
<script src="assets/dashboard.js"></script>
<?php endif; ?>
</body></html>
