<?php

namespace App\Services;

use App\Core\Env;
use App\Core\Logger;
use App\Core\Mailer;
use App\Models\User;
use App\Repositories\AuthDeviceRepository;
use App\Repositories\LoginAttemptRepository;
use App\Repositories\PasswordResetRepository;
use App\Repositories\UserRepository;

/**
 * "Forgot password" — emailed, single-use, short-lived reset link.
 *
 *  1. request   : the user types an email. Whatever the answer, the screen says the same thing
 *                 (no way to find out which emails have an account).
 *  2. link      : {APP_URL}/reset-password?token=<64 hex>. Only sha256(token) is stored; the link works once,
 *                 for RESET_TOKEN_MINUTES (default 15), and a newer link cancels older ones.
 *  3. reset     : new password -> password changed, auth_version bumped (all sessions end), every remembered
 *                 device removed, pending 2FA codes cancelled. The user is NOT signed in: they sign in normally
 *                 (so the email 2FA step still applies).
 */
class PasswordResetService
{
    public const MAX_PER_EMAIL = 3;    // requests per email per hour
    public const MAX_PER_IP    = 10;   // requests per IP per hour
    public const WINDOW_MIN    = 60;

    public function __construct(
        private PasswordResetRepository $resets   = new PasswordResetRepository(),
        private UserRepository          $users    = new UserRepository(),
        private LoginAttemptRepository  $attempts = new LoginAttemptRepository(),
    ) {}

    public static function lifetimeMinutes(): int
    {
        return min(1440, max(1, (int) Env::get('RESET_TOKEN_MINUTES', '15')));
    }

    public static function normalizeEmail(string $email): string
    {
        return strtolower(trim($email));
    }

    // ── Step 1: request ──────────────────────────────────────────

    /** Too many requests from this IP or for this address? (Counts unknown addresses too, so it reveals nothing.) */
    public function isThrottled(string $email, string $ip): bool
    {
        return $this->resets->countRequestsForIp($ip, self::WINDOW_MIN) >= self::MAX_PER_IP
            || $this->resets->countRequestsForEmail($email, self::WINDOW_MIN) >= self::MAX_PER_EMAIL;
    }

    public function recordRequest(string $email, string $ip): void
    {
        $this->resets->recordRequest($ip, $email);
    }

    /**
     * Create the token and send the email when the address belongs to a user.
     * Never throws and never tells the caller whether the account exists.
     */
    public function issueAndSend(string $email, string $ip): void
    {
        try {
            $user = ($email !== '' && strlen($email) <= 190 && filter_var($email, FILTER_VALIDATE_EMAIL))
                ? $this->users->findByEmail($email) : null;

            if (!$user) {
                Logger::info('password_reset.requested_unknown', ['ip' => $ip]);
                return;
            }

            $base = self::baseUrl();
            if ($base === null) {
                Logger::error('password_reset.no_app_url', [
                    'hint' => 'Set APP_URL in .env (e.g. https://docs.example.com) — reset links are not sent without it in production.',
                ]);
                return;
            }

            $token = bin2hex(random_bytes(32));
            $this->resets->create((int) $user->id, hash('sha256', $token), $ip, self::lifetimeMinutes());

            $link = $base . '/reset-password?token=' . $token;
            $this->sendLinkMail($user, $link, $ip);

            Logger::info('password_reset.link_sent', ['uid' => $user->id, 'ip' => $ip, 'minutes' => self::lifetimeMinutes()]);
        } catch (\Throwable $e) {
            Logger::error('password_reset.send_failed', ['ip' => $ip, 'error' => $e->getMessage()]);
        }
    }

    /**
     * Public address of the app, without a trailing slash (includes the sub-folder, e.g. https://host/DocEditor).
     * APP_URL is used when set. Otherwise the request's Host header is used only outside production or on
     * localhost: on a public server a forged Host header could make the email point to an attacker's site.
     */
    public static function baseUrl(): ?string
    {
        $app = trim((string) Env::get('APP_URL', ''));
        if ($app !== '' && preg_match('#^https?://[A-Za-z0-9.\-]+(:\d+)?(/[^\s?\#]*)?$#', $app)
            && !str_contains($app, '://example.com')) {
            return rtrim($app, '/');
        }

        $host = (string) ($_SERVER['HTTP_HOST'] ?? '');
        if (!preg_match('/^[A-Za-z0-9.\-]+(:\d{1,5})?$/', $host)) return null;
        $hostOnly = strtolower(explode(':', $host)[0]);
        $local    = in_array($hostOnly, ['localhost', '127.0.0.1'], true);
        $prod     = strtolower((string) Env::get('APP_ENV', 'production')) === 'production';
        if ($prod && !$local) return null;

        return (\App\Core\Request::isHttps() ? 'https' : 'http') . '://' . $host . (defined('BASE_URL') ? BASE_URL : '');
    }

    // ── Step 2: check a link ─────────────────────────────────────

    public function isTokenValid(string $token): bool
    {
        return self::wellFormed($token) && $this->resets->findValid(hash('sha256', $token)) !== null;
    }

    public static function wellFormed(string $token): bool
    {
        return (bool) preg_match('/^[a-f0-9]{64}$/', $token);
    }

    // ── Step 3: set the new password ─────────────────────────────

    /**
     * @return array{ok:bool, error?:string, fatal?:bool}  fatal = the link is no longer usable
     */
    public function reset(string $token, string $password, string $confirm, string $ip): array
    {
        if (!self::wellFormed($token)) return ['ok' => false, 'fatal' => true, 'error' => 'This link is invalid or has expired.'];

        // Cheap checks first: a typo must not burn the link
        if ($msg = UserService::passwordError($password)) return ['ok' => false, 'error' => $msg];
        if ($password !== $confirm)                        return ['ok' => false, 'error' => 'The two passwords do not match.'];

        $db   = $this->resets->db();
        $hash = hash('sha256', $token);

        $db->beginTransaction();
        try {
            $row = $this->resets->findValid($hash, lock: true);
            $user = $row ? $this->users->findById((int) $row['user_id']) : null;
            if (!$row || !$user) {
                $db->rollBack();
                Logger::warning('password_reset.bad_token', ['ip' => $ip]);
                return ['ok' => false, 'fatal' => true, 'error' => 'This link is invalid or has expired.'];
            }
            if (password_verify($password, $user->passwordHash)) {
                $db->rollBack();
                return ['ok' => false, 'error' => 'Choose a password different from your current one.'];
            }

            $this->resets->markUsed((int) $row['id']);
            $this->users->updatePassword((int) $user->id, password_hash($password, PASSWORD_DEFAULT)); // also bumps auth_version
            $this->resets->invalidateAllForUser((int) $user->id);
            (new AuthDeviceRepository())->deleteOthers((int) $user->id, 0);                           // every remembered device
            $db->prepare('UPDATE two_factor_codes SET used_at = NOW() WHERE user_id = ? AND used_at IS NULL')->execute([$user->id]);
            $db->commit();
        } catch (\Throwable $e) {
            if ($db->inTransaction()) $db->rollBack();
            Logger::error('password_reset.failed', ['ip' => $ip, 'error' => $e->getMessage()]);
            return ['ok' => false, 'error' => 'Something went wrong. Please try again.'];
        }

        $this->attempts->clear($ip, strtolower($user->email));
        Logger::info('password_reset.done', ['uid' => $user->id, 'ip' => $ip]);
        $this->sendChangedMail($user, $ip);

        return ['ok' => true];
    }

    // ── Emails ───────────────────────────────────────────────────

    private function sendLinkMail(User $user, string $link, string $ip): void
    {
        $app  = (string) Env::get('APP_NAME', 'DocEditor');
        $mins = self::lifetimeMinutes();
        $name = $user->name !== '' ? $user->name : 'there';

        // Keep the link in the first lines of the plain text (the log mail driver only keeps the first 500 characters).
        $plain = "Reset your {$app} password:\n{$link}\n\n"
               . "This link works once and expires in {$mins} minutes.\n"
               . "Requested from IP {$ip}. If you did not ask for this, ignore this email: your password stays unchanged.";

        $html = '<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1f2937;max-width:480px">'
              . '<p>Hello ' . e($name) . ',</p>'
              . '<p>We received a request to reset your ' . e($app) . ' password. This link works once and expires in <b>'
              . (int) $mins . ' minutes</b>.</p>'
              . '<p><a href="' . e($link) . '" style="display:inline-block;background:#3771c8;color:#fff;text-decoration:none;'
              . 'padding:10px 18px;border-radius:6px;font-weight:bold">Reset my password</a></p>'
              . '<p style="font-size:12px;color:#6b7280">Button not working? Copy this address into your browser:<br>'
              . '<span style="word-break:break-all">' . e($link) . '</span></p>'
              . '<p style="font-size:12px;color:#6b7280">Requested from IP ' . e($ip) . '. If you did not ask for this, '
              . 'ignore this email: your password stays unchanged.</p></div>';

        Mailer::send(toAddress: $user->email, toName: $user->name, subject: "Reset your {$app} password", html: $html, plain: $plain);
    }

    private function sendChangedMail(User $user, string $ip): void
    {
        try {
            $app   = (string) Env::get('APP_NAME', 'DocEditor');
            $plain = "Your {$app} password was just changed (from IP {$ip}) and every signed-in device was signed out.\n"
                   . "If this was not you, reset your password again right away and check your email account.";
            $html  = '<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1f2937;max-width:480px">'
                   . '<p>Your ' . e($app) . ' password was just changed (from IP ' . e($ip) . ') and every signed-in device was signed out.</p>'
                   . '<p>If this was not you, reset your password again right away and check your email account.</p></div>';
            Mailer::send(toAddress: $user->email, toName: $user->name, subject: "Your {$app} password was changed", html: $html, plain: $plain);
        } catch (\Throwable $e) {
            Logger::warning('password_reset.notice_failed', ['uid' => $user->id, 'error' => $e->getMessage()]);
        }
    }
}
