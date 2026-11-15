<?php use App\Core\Csrf; ?>
<main class="auth-wrap">
  <form class="auth-card" method="post" action="<?= BASE_URL ?>/reset-password" id="reset-form">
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
    <h1>Choose a new password</h1>

    <?php if ($error): ?>
      <div class="alert alert-error" role="alert"><?= e($error) ?></div>
    <?php endif; ?>

    <div class="field">
      <label for="password">New password</label>
      <input id="password" type="password" name="password" required autofocus
             autocomplete="new-password" minlength="<?= (int) $min ?>" maxlength="72">
      <div style="font-size:12px;color:#7a8090;margin-top:4px">At least <?= (int) $min ?> characters.</div>
    </div>
    <div class="field">
      <label for="confirm_password">Confirm new password</label>
      <input id="confirm_password" type="password" name="confirm_password" required
             autocomplete="new-password" minlength="<?= (int) $min ?>" maxlength="72">
    </div>

    <p style="font-size:12px;color:#7a8090;line-height:1.5;margin:0 0 6px">
      Once changed, you will be signed out everywhere and asked to sign in again.
    </p>

    <button type="submit" class="btn btn-primary auth-submit">
      <i class="fa-solid fa-key"></i> Change password
    </button>

    <div style="text-align:center;margin-top:16px">
      <a href="<?= BASE_URL ?>/login" style="font-size:13px;color:#5a6070;text-decoration:none">
        <i class="fa-solid fa-arrow-left"></i> Back to sign in
      </a>
    </div>
  </form>
</main>
<script>
document.getElementById('reset-form').addEventListener('submit', function (e) {
  var a = document.getElementById('password'), b = document.getElementById('confirm_password');
  if (a.value !== b.value) { e.preventDefault(); b.setCustomValidity('The two passwords do not match.'); b.reportValidity(); }
});
document.getElementById('confirm_password').addEventListener('input', function () { this.setCustomValidity(''); });
</script>
