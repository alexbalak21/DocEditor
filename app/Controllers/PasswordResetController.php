<?php

namespace App\Controllers;

use App\Core\Request;
use App\Core\Response;
use App\Core\Session;
use App\Services\PasswordResetService;

/** "Forgot password" screens: ask for a link, open the link, choose a new password. */
class PasswordResetController
{
    private const SESSION_KEY = 'reset_token';

    // ── 1. Ask for a link ────────────────────────────────────────

    public function showForgot(): void
    {
        Response::view('auth.forgot', [
            'title' => 'Forgot password',
            'error' => Session::pull('forgot_error'),
            'sent'  => (bool) Session::pull('forgot_sent', false),
            'email' => (string) Session::pull('forgot_email', ''),
            'mins'  => PasswordResetService::lifetimeMinutes(),
        ], layout: 'auth');
    }

    public function sendLink(): void
    {
        $request = new Request();
        $email   = PasswordResetService::normalizeEmail((string) $request->input('email', ''));
        $ip      = Request::ip();
        $svc     = new PasswordResetService();

        if ($svc->isThrottled($email, $ip)) {
            Session::flash('forgot_error', 'Too many requests. Please wait a while before trying again.');
            Session::flash('forgot_email', $email);
            Response::redirect('/forgot-password');
        }

        $svc->recordRequest($email, $ip);
        Session::flash('forgot_sent', true);

        // Answer immediately, then do the lookup/sending: unknown and known addresses take the same time
        // from the visitor's point of view (no account discovery through response timing).
        $this->finishAndContinue(BASE_URL . '/forgot-password');
        $svc->issueAndSend($email, $ip);
        exit;
    }

    // ── 2. Open the emailed link ─────────────────────────────────

    public function showReset(): void
    {
        $request = new Request();
        $svc     = new PasswordResetService();
        Session::start();

        // Arrived from the email: move the token out of the address bar (history, screenshots, Referer)
        $given = (string) $request->query('token', '');
        if ($given !== '') {
            unset($_SESSION[self::SESSION_KEY]);
            if ($svc->isTokenValid($given)) {
                $_SESSION[self::SESSION_KEY] = $given;
                Response::redirect('/reset-password');
            }
            $this->linkInvalid();
        }

        $token = (string) ($_SESSION[self::SESSION_KEY] ?? '');
        if ($token === '' || !$svc->isTokenValid($token)) {
            $this->linkInvalid();
        }

        Response::view('auth.reset', [
            'title'  => 'Choose a new password',
            'error'  => Session::pull('reset_error'),
            'min'    => \App\Services\UserService::PASSWORD_MIN,
        ], layout: 'auth');
    }

    // ── 3. Save the new password ─────────────────────────────────

    public function reset(): void
    {
        $request = new Request();
        Session::start();
        $token = (string) ($_SESSION[self::SESSION_KEY] ?? '');
        if ($token === '') $this->linkInvalid();

        $result = (new PasswordResetService())->reset(
            $token,
            (string) $request->input('password', ''),
            (string) $request->input('confirm_password', ''),
            Request::ip(),
        );

        if (!$result['ok']) {
            if (!empty($result['fatal'])) {
                unset($_SESSION[self::SESSION_KEY]);
                Session::flash('forgot_error', $result['error']);
                Response::redirect('/forgot-password');
            }
            Session::flash('reset_error', $result['error']);
            Response::redirect('/reset-password');
        }

        unset($_SESSION[self::SESSION_KEY]);
        session_regenerate_id(true);
        Session::flash('login_success', 'Your password has been changed. Sign in with your new password.');
        Response::redirect('/login');
    }

    // ── helpers ──────────────────────────────────────────────────

    private function linkInvalid(): never
    {
        unset($_SESSION[self::SESSION_KEY]);
        Session::flash('forgot_error', 'This reset link is invalid, expired or was already used. Request a new one below.');
        Response::redirect('/forgot-password');
    }

    /** Send the redirect to the browser now, keep the script running for the slow part (mail). */
    private function finishAndContinue(string $location): void
    {
        ignore_user_abort(true);
        @set_time_limit(30);
        session_write_close();                       // flash messages are saved before we let go of the browser
        http_response_code(302);
        header('Location: ' . $location);
        header('Content-Length: 0');
        header('Connection: close');
        if (function_exists('fastcgi_finish_request')) {
            fastcgi_finish_request();
        } else {
            while (ob_get_level() > 0) @ob_end_flush();
            flush();
        }
    }
}
