<?php
// Local test server only, locked to the restored database.
if (PHP_SAPI !== 'cli-server' || getenv('RMS_DB_NAME') !== 'renter_rollout_test') { http_response_code(503); exit; }
$path = rawurldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH));
if (realpath($_SERVER['DOCUMENT_ROOT']) !== realpath(__DIR__ . '/../website')) { http_response_code(503); exit; }
if (preg_match('~(^|/)(\.|tests/|tools/|backend/|includes/|migrations/)|credentials\.php|/config\.php|/db\.php~', $path)) { http_response_code(403); exit; }
if (preg_match('~^/uploads/(documents|aadhaar|agreements|bills|queries|meter_readings|profiles)(?:/|$)~i', $path)) {
    if (!preg_match('~^/uploads/([^/]+)/([^/]+)$~D', $path, $parts)) { http_response_code(403); exit; }
    $_GET = ['folder'=>$parts[1], 'file'=>$parts[2]];
    require __DIR__ . '/../website/view_document.php';
    return true;
}
return false;
