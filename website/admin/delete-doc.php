<?php
// admin/delete-doc.php
require_once "../db.php";
session_start();

if (!isset($_SESSION['admin'])) {
    header("Location: login.php");
    exit;
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    header('Allow: POST');
    http_response_code(405);
    exit;
}

if (!verifyCsrfToken($_POST['csrf'] ?? '')) {
    http_response_code(403);
    die("Security validation failed. Access denied.");
}

$user_id = isset($_POST['user_id']) ? (int)$_POST['user_id'] : 0;
$type = isset($_POST['type']) ? $_POST['type'] : '';

if ($user_id <= 0 || !in_array($type, ['aadhaar', 'agreement', 'electricity'])) {
    die("Invalid request.");
}

// Removing the owner's pointer immediately revokes outstanding document grants.
$fields = [
    'aadhaar' => 'aadhaar_file=NULL',
    'agreement' => 'agreement_document=NULL, agreement_upload_date=NULL, agreement_expiry_date=NULL',
    'electricity' => 'electricity_document=NULL, electricity_upload_date=NULL',
];
$stmt = $conn->prepare("UPDATE users SET {$fields[$type]} WHERE id=?");
$stmt->bind_param('i',$user_id);
if (!$stmt->execute()) { http_response_code(503); exit('Document update failed.'); }

header("Location: view-renter.php?id=" . $user_id . "&success=doc_deleted");
exit;
