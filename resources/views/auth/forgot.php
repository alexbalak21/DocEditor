<?php use App\Core\Csrf; ?>
<main class="auth-wrap">
  <form class="auth-card" method="post" action="<?= BASE_URL ?>/forgot-password">
    <?= Csrf::field() ?>

    <div class="auth-brand">
      <svg width="26" height="26" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg">
        <rect x="3" y="2" width="14" height="16" rx="2" fill="rgba(55,113,200,0.15)" stroke="#3771c8" stroke-width="1.5"/>
        <line x1="6" y1="7" x2="14" y2="7" stroke="#3771c8" stroke-width="1.2"/>
        <line x1="6" y1="10" x2="14" y2="10" stroke="#3771c8" stroke-width="1.2"/>
        <line x1="6" y1="13" x2="11" y2="13" stroke="#3771c8" stroke-width="1.2"/>
      </svg>
      DocEditor
    </div>
    <h1>Forgot password</h1>

    <?php if ($sent): ?>
      <div class="alert alert-success" role="status">
        If an account exists for this email address, we have sent a reset link to it.
        The link works once and expires in <?= (int) $mins ?> minutes.
      </div>
      <p style="font-size:13px;color:#5a6070;line-height:1.5;margin:0 0 16px">
        Nothing in your inbox? Check the spam folder, or request a new link.
      </p>
      <a href="<?= BASE_URL ?>/forgot-password" style="font-size:13px;color:var(--ui-primary);text-decoration:none">
        <i class="fa-solid fa-rotate-right"></i> Request another link
      </a>
    <?php else: ?>
      <?php if ($error): ?>
        <div class="alert alert-error" role="alert"><?= e($error) ?></div>
      <?php endif; ?>

      <p style="font-size:13px;color:#5a6070;line-height:1.5;margin:0 0 14px">
        Enter your email address. We will send you a link to choose a new password.
        The link expires in <?= (int) $mins ?> minutes.
      </p>
      <div class="field">
        <label for="email">Email</label>
        <input id="email" type="email" name="email" value="<?= e($email) ?>" required autofocus
               autocomplete="username" maxlength="190">
      </div>
      <button type="submit" class="btn btn-primary auth-submit">
        <i class="fa-solid fa-paper-plane"></i> Send reset link
      </button>
    <?php endif; ?>

    <div style="text-align:center;margin-top:16px">
      <a href="<?= BASE_URL ?>/login" style="font-size:13px;color:#5a6070;text-decoration:none">
        <i class="fa-solid fa-arrow-left"></i> Back to sign in
      </a>
    </div>
  </form>
</main>
