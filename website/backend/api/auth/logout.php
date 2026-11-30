<?php
require_once __DIR__ . '/../config/database.php';
require_once __DIR__ . '/../../includes/api_auth.php';
header('Cache-Control: no-store');
if ($_SERVER['REQUEST_METHOD'] !== 'POST') { http_response_code(405); exit; }
$token = api_request_token();
if (api_foreign_token($token)) {
    http_response_code(403);
    echo json_encode(['status'=>'error','message'=>'Session belongs to a different workspace.']);
    exit;
}
$identity = api_validate_token($conn, $token);
if ($identity) {
    $hash = hash('sha256', $token);
    accounting_atomic($conn, function () use ($conn, $hash, $identity) {
        accounting_query($conn, "DELETE FROM auth_refresh_sessions WHERE access_hash='$hash'");
        accounting_query($conn, "UPDATE api_sessions SET revoked_at=NOW() WHERE token_hash='$hash'");
        auth_audit($conn, 'LOGOUT', $identity['role'], $identity['id']);
    });
}
echo json_encode(['status'=>'success']);
