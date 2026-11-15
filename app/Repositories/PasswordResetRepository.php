<?php

namespace App\Repositories;

use App\Core\Database;
use PDO;

/** Password-reset tokens (hashed) and the request log used for rate limiting. */
class PasswordResetRepository
{
    private PDO $db;

    public function __construct()
    {
        $this->db = Database::getInstance();
    }

    public function db(): PDO
    {
        return $this->db;
    }

    // ── Rate limiting ───────────────────────────────────────────

    public function recordRequest(string $ip, string $email): void
    {
        $this->db->prepare('INSERT INTO password_reset_requests (ip, email_hash) VALUES (?, ?)')
                 ->execute([substr($ip, 0, 45), hash('sha256', $email)]);
        $this->db->exec('DELETE FROM password_reset_requests WHERE requested_at < NOW() - INTERVAL 1 DAY');
        $this->db->exec('DELETE FROM password_resets WHERE expires_at < NOW() - INTERVAL 1 DAY');
    }

    public function countRequestsForIp(string $ip, int $minutes): int
    {
        $stmt = $this->db->prepare(
            'SELECT COUNT(*) FROM password_reset_requests WHERE ip = ? AND requested_at > NOW() - INTERVAL ' . (int) $minutes . ' MINUTE'
        );
        $stmt->execute([$ip]);
        return (int) $stmt->fetchColumn();
    }

    public function countRequestsForEmail(string $email, int $minutes): int
    {
        $stmt = $this->db->prepare(
            'SELECT COUNT(*) FROM password_reset_requests WHERE email_hash = ? AND requested_at > NOW() - INTERVAL ' . (int) $minutes . ' MINUTE'
        );
        $stmt->execute([hash('sha256', $email)]);
        return (int) $stmt->fetchColumn();
    }

    // ── Tokens ──────────────────────────────────────────────────

    /** Create a token row; any earlier unused link of this user stops working. */
    public function create(int $userId, string $tokenHash, string $ip, int $minutes): void
    {
        $this->db->prepare('UPDATE password_resets SET used_at = NOW() WHERE user_id = ? AND used_at IS NULL')
                 ->execute([$userId]);
        $this->db->prepare(
            'INSERT INTO password_resets (user_id, token_hash, ip, expires_at)
             VALUES (?, ?, ?, NOW() + INTERVAL ' . (int) $minutes . ' MINUTE)'
        )->execute([$userId, $tokenHash, substr($ip, 0, 45)]);
    }

    /** Row of a token that is unused and not expired, or null. $lock = SELECT ... FOR UPDATE (inside a transaction). */
    public function findValid(string $tokenHash, bool $lock = false): ?array
    {
        $stmt = $this->db->prepare(
            'SELECT * FROM password_resets WHERE token_hash = ? AND used_at IS NULL AND expires_at > NOW() LIMIT 1'
            . ($lock ? ' FOR UPDATE' : '')
        );
        $stmt->execute([$tokenHash]);
        $row = $stmt->fetch();
        return $row ?: null;
    }

    public function markUsed(int $id): void
    {
        $this->db->prepare('UPDATE password_resets SET used_at = NOW() WHERE id = ?')->execute([$id]);
    }

    public function invalidateAllForUser(int $userId): void
    {
        $this->db->prepare('UPDATE password_resets SET used_at = NOW() WHERE user_id = ? AND used_at IS NULL')
                 ->execute([$userId]);
    }
}
