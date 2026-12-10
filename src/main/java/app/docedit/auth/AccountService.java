package app.docedit.auth;

import java.security.SecureRandom;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.AppLogger;
import app.docedit.common.ClientInfo;
import app.docedit.crypto.Hashes;
import app.docedit.crypto.SecretBox;
import app.docedit.crypto.Totp;
import app.docedit.user.User;
import app.docedit.user.UserRepository;
import com.auth0.jwt.exceptions.JWTVerificationException;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AccountService {

    public record LoginResult(User user, boolean twoFactor, String pendingToken,
                              DeviceService.Issued issued, String accessToken) {}

    public record TotpSetup(String secret, String otpauthUri) {}

    private static final String CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";   // no 0/O/1/I
    private static final int MIN_PASSWORD = 10;
    private static final SecureRandom RANDOM = new SecureRandom();

    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder(12);   // reads $2a/$2b/$2y
    private final String dummyHash = encoder.encode("dummy-password-for-constant-time");

    private final UserRepository users;
    private final DeviceService devices;
    private final ThrottleService throttle;
    private final RecoveryCodeRepository recovery;
    private final JwtService jwt;
    private final SecretBox secretBox;
    private final Hashes hashes;
    private final AppLogger log;

    public AccountService(UserRepository users, DeviceService devices, ThrottleService throttle,
                          RecoveryCodeRepository recovery, JwtService jwt, SecretBox secretBox,
                          Hashes hashes, AppLogger log) {
        this.users = users;
        this.devices = devices;
        this.throttle = throttle;
        this.recovery = recovery;
        this.jwt = jwt;
        this.secretBox = secretBox;
        this.hashes = hashes;
        this.log = log;
    }

    public String hashPassword(String raw) {
        return encoder.encode(raw);
    }

    public Map<String, Object> view(User u) {
        return Api.map("id", u.id(), "name", u.name(), "email", u.email(), "totp_enabled", u.totpEnabled());
    }

    // ------------------------------------------------------------------ login

    public LoginResult login(String email, String password, boolean remember, ClientInfo ci) {
        String e = email == null ? "" : email.trim().toLowerCase();
        String pw = password == null ? "" : password;
        throttle.checkLogin(e, ci.ip());

        User u = users.findByEmail(e).orElse(null);
        boolean ok;
        if (u != null) {
            ok = encoder.matches(pw, u.passwordHash());
        } else {
            encoder.matches(pw, dummyHash);          // equalise timing for unknown emails
            ok = false;
        }
        if (!ok) {
            throttle.recordLogin(e, ci.ip(), false);
            log.warn("Login failed", Map.of("email", e, "ip", ci.ip()));
            throw ApiError.unauthorized("invalid_credentials", "Invalid email or password.");
        }
        throttle.recordLogin(e, ci.ip(), true);
        if (u.totpEnabled()) {
            return new LoginResult(u, true, jwt.issuePending(u.id(), remember), null, null);
        }
        return issueSession(u, remember, ci);
    }

    public LoginResult verifyTwoFactor(String pendingToken, String code, ClientInfo ci) {
        if (pendingToken == null) throw ApiError.unauthorized("two_factor_expired", "Sign in again.");
        JwtService.PendingClaims p;
        try {
            p = jwt.verifyPending(pendingToken);
        } catch (JWTVerificationException ex) {
            throw ApiError.unauthorized("two_factor_expired", "Sign in again.");
        }
        User u = users.findById(p.userId()).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        if (!u.totpEnabled()) throw ApiError.unauthorized("two_factor_expired", "Sign in again.");
        requireSecondFactor(u, code, ci.ip(), true);
        log.info("Login with 2FA", Map.of("user", u.id(), "ip", ci.ip()));
        return issueSession(u, p.remember(), ci);
    }

    private LoginResult issueSession(User u, boolean remember, ClientInfo ci) {
        DeviceService.Issued issued = devices.issue(u.id(), u.authVersion(), remember, ci);
        log.info("Login", Map.of("user", u.id(), "ip", ci.ip(), "device", issued.deviceId()));
        return new LoginResult(u, false, null, issued, jwt.issueAccess(u.id(), issued.deviceId(), u.authVersion()));
    }

    // ------------------------------------------------------------------ profile

    public void updateProfile(long userId, String name, String email) {
        String n = name == null ? "" : name.trim();
        String e = email == null ? "" : email.trim().toLowerCase();
        if (n.isEmpty() || n.length() > 120) throw ApiError.unprocessable("validation", "Name is required (max 120 characters).");
        if (!e.matches("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$") || e.length() > 190) throw ApiError.unprocessable("validation", "A valid email is required.");
        if (users.findByEmail(e).filter(o -> o.id() != userId).isPresent()) {
            throw ApiError.conflict("email_taken", "This email is already used.", null);
        }
        users.updateProfile(userId, n, e);
    }

    /** @return the new auth_version; the caller must re-issue the access cookie. */
    @Transactional(noRollbackFor = ApiError.class)
    public int changePassword(long userId, long deviceId, String current, String next) {
        User u = users.findById(userId).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        if (current == null || !encoder.matches(current, u.passwordHash())) {
            throw ApiError.unprocessable("invalid_password", "Current password is incorrect.");
        }
        checkPasswordStrength(next);
        users.setPassword(userId, encoder.encode(next));
        int av = invalidateOtherSessions(userId, deviceId);
        log.info("Password changed", Map.of("user", userId));
        return av;
    }

    // ------------------------------------------------------------------ 2FA management

    public TotpSetup startTotpSetup(long userId) {
        User u = users.findById(userId).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        if (u.totpEnabled()) throw ApiError.conflict("already_enabled", "Two-factor authentication is already enabled.", null);
        String secret = Totp.generateSecret();
        users.setPendingSecret(userId, secretBox.encrypt(secret));
        return new TotpSetup(secret, Totp.uri("DocEditor", u.email(), secret));
    }

    public record EnableResult(List<String> recoveryCodes, int authVersion) {}

    @Transactional(noRollbackFor = ApiError.class)
    public EnableResult enableTotp(long userId, long deviceId, String code, String ip) {
        User u = users.findById(userId).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        if (u.totpEnabled()) throw ApiError.conflict("already_enabled", "Two-factor authentication is already enabled.", null);
        if (u.totpPendingSecret() == null) throw ApiError.unprocessable("no_setup", "Start the setup first.");
        throttle.checkTotp(userId, ip);
        long step = Totp.verify(secretBox.decrypt(u.totpPendingSecret()), code == null ? "" : code.replaceAll("\\s", ""),
                Instant.now().getEpochSecond(), 1);
        if (step < 0) {
            throttle.recordTotpFailure(userId, ip);
            throw ApiError.unprocessable("invalid_code", "Invalid code.");
        }
        users.enableTotp(userId, step);
        List<String> codes = newRecoveryCodes(userId);
        int av = invalidateOtherSessions(userId, deviceId);
        log.info("2FA enabled", Map.of("user", userId));
        return new EnableResult(codes, av);
    }

    @Transactional(noRollbackFor = ApiError.class)
    public int disableTotp(long userId, long deviceId, String password, String code, String ip) {
        User u = requirePasswordAndCode(userId, password, code, ip);
        users.disableTotp(u.id());
        recovery.deleteAll(u.id());
        int av = invalidateOtherSessions(userId, deviceId);
        log.info("2FA disabled", Map.of("user", userId));
        return av;
    }

    @Transactional(noRollbackFor = ApiError.class)
    public List<String> regenerateRecoveryCodes(long userId, String password, String code, String ip) {
        User u = requirePasswordAndCode(userId, password, code, ip);
        List<String> codes = newRecoveryCodes(u.id());
        log.info("Recovery codes regenerated", Map.of("user", userId));
        return codes;
    }

    // ------------------------------------------------------------------ helpers

    private User requirePasswordAndCode(long userId, String password, String code, String ip) {
        User u = users.findById(userId).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        if (!u.totpEnabled()) throw ApiError.unprocessable("not_enabled", "Two-factor authentication is not enabled.");
        if (password == null || !encoder.matches(password, u.passwordHash())) {
            throw ApiError.unprocessable("invalid_password", "Password is incorrect.");
        }
        requireSecondFactor(u, code, ip, false);
        return u;
    }

    /** TOTP (replay-guarded) or single-use recovery code. */
    private void requireSecondFactor(User u, String code, String ip, boolean login) {
        throttle.checkTotp(u.id(), ip);
        if (!consumeSecondFactor(u, code)) {
            throttle.recordTotpFailure(u.id(), ip);
            log.warn("Invalid 2FA code", Map.of("user", u.id(), "ip", ip));
            throw login ? ApiError.unauthorized("invalid_code", "Invalid code.")
                        : ApiError.unprocessable("invalid_code", "Invalid code.");
        }
    }

    private boolean consumeSecondFactor(User u, String code) {
        String norm = code == null ? "" : code.replaceAll("[\\s-]", "");
        if (norm.matches("\\d{6}")) {
            long step = Totp.verify(secretBox.decrypt(u.totpSecret()), norm, Instant.now().getEpochSecond(), 1);
            return step >= 0 && users.advanceTotpStep(u.id(), step);
        }
        if (norm.isEmpty()) return false;
        return recovery.consume(u.id(), hashes.hmacHex(norm.toUpperCase()));
    }

    private List<String> newRecoveryCodes(long userId) {
        List<String> plain = new ArrayList<>();
        List<String> hmacs = new ArrayList<>();
        for (int i = 0; i < 10; i++) {
            StringBuilder sb = new StringBuilder();
            for (int j = 0; j < 10; j++) sb.append(CODE_ALPHABET.charAt(RANDOM.nextInt(CODE_ALPHABET.length())));
            plain.add(sb.substring(0, 5) + "-" + sb.substring(5));
            hmacs.add(hashes.hmacHex(sb.toString()));
        }
        recovery.replaceAll(userId, hmacs);
        return plain;
    }

    /** Bumps auth_version, revokes all other devices, re-stamps the current one. */
    private int invalidateOtherSessions(long userId, long deviceId) {
        int av = users.bumpAuthVersion(userId);
        devices.revokeOthers(userId, deviceId);
        devices.restamp(deviceId, av);
        return av;
    }

    private void checkPasswordStrength(String pw) {
        if (pw == null || pw.length() < MIN_PASSWORD) {
            throw ApiError.unprocessable("weak_password", "Password must be at least " + MIN_PASSWORD + " characters.");
        }
        if (pw.length() > 200) throw ApiError.unprocessable("weak_password", "Password is too long.");
    }
}
