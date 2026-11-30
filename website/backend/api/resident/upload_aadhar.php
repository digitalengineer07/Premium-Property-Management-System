<?php
require_once __DIR__ . "/../../../db.php";
require_once __DIR__ . '/../../includes/api_auth.php';
$api_identity = api_require_auth($conn, 'resident');

header("Access-Control-Allow-Origin: *");
header("Content-Type: application/json; charset=UTF-8");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Authorization, Content-Type");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

require_once __DIR__ . '/../../includes/upload_validation.php';
$user_id = (int)$api_identity['id'];

// Check if file is uploaded
if (!isset($_FILES['document']) || $_FILES['document']['error'] !== UPLOAD_ERR_OK) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "No file uploaded or upload error occurred."]);
    exit;
}

$file = $_FILES['document'];
$fileTmpName = $file['tmp_name'];
$fileExt = validated_upload_extension($file, true);
if ($fileExt === null) {
    http_response_code(400);
    echo json_encode(["status" => "error", "message" => "Invalid file format. Only JPG, PNG, and PDF are allowed."]);
    exit;
}

// Ensure Upload Directory Exists
$uploadDir = __DIR__ . "/../../../uploads/documents/";
if (!is_dir($uploadDir)) {
    mkdir($uploadDir, 0755, true);
}

// Generate unique filename to avoid overwrites
$newFileName = "aadhar_" . $user_id . "_" . bin2hex(random_bytes(16)) . "." . $fileExt;
$destPath = $uploadDir . $newFileName;
$dbPath = "uploads/documents/" . $newFileName; // Path relative to root for DB

if (move_uploaded_file($fileTmpName, $destPath)) {
    try {
        // Update database
        $stmt = mysqli_prepare($conn, "UPDATE users SET aadhaar_file = ? WHERE id = ?");
        mysqli_stmt_bind_param($stmt, "si", $dbPath, $user_id);
        
        if (mysqli_stmt_execute($stmt)) {
            echo json_encode([
                "status" => "success",
                "message" => "Document uploaded successfully.",
                "file_path" => $dbPath
            ]);
        } else {
            throw new Exception("Database update failed.");
        }
        mysqli_stmt_close($stmt);

    } catch (Throwable $e) {
        unlink($destPath);
        http_response_code(500);
        echo json_encode(["status" => "error", "message" => "Failed to update record"]);
    }
} else {
    http_response_code(500);
    echo json_encode(["status" => "error", "message" => "Failed to move uploaded file."]);
}
?>
