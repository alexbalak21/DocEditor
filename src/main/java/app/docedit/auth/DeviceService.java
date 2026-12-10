package app.docedit.auth;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import app.docedit.common.ApiError;
import app.docedit.common.AppLogger;
import app.docedit.common.ClientInfo;
import app.docedit.config.AppProperties;
import app.docedit.crypto.Hashes;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Browser/session devices: issue, rotate refresh validators, theft detection, revoke. */
@Service
public class DeviceService {

    public record Issued(long deviceId, String refreshValue, Duration cookieMaxAge) {}

    /** newRefreshValue == null means "keep the current refresh cookie". */
    public record RefreshResult(long userId, long deviceId, int authVersion, String newRefreshValue, Duration cookieMaxAge) {}

    public record DeviceRow(long id, long userId, String selector, String validatorHash, String prevHash,
                            OffsetDateTime prevValidUntil, String browser, String os, String ip, boolean remember,
                            int authVersion, int userAuthVersion, OffsetDateTime rotatedAt, OffsetDateTime expiresAt,
                            OffsetDateTime absoluteExpiresAt, OffsetDateTime revokedAt) {}

    private static final int MAX_DEVICES = 20;

    private static final String SELECT = """
            SELECT d.id, d.user_id, d.selector, d.validator_hash, d.prev_hash, d.prev_valid_until, d.browser, d.os,
                   d.ip, d.remember, d.auth_version, u.auth_version AS user_av, d.rotated_at, d.expires_at,
                   d.absolute_expires_at, d.revoked_at
            FROM auth_devices d JOIN users u ON u.id = d.user_id""";

    private static final RowMapper<DeviceRow> MAPPER = (rs, i) -> new DeviceRow(
            rs.getLong("id"), rs.getLong("user_id"), rs.getString("selector"), rs.getString("validator_hash"),
            rs.getString("prev_hash"), rs.getObject("prev_valid_until", OffsetDateTime.class),
            rs.getString("browser"), rs.getString("os"), rs.getString("ip"), rs.getBoolean("remember"),
            rs.getInt("auth_version"), rs.getInt("user_av"), rs.getObject("rotated_at", OffsetDateTime.class),
            rs.getObject("expires_at", OffsetDateTime.class), rs.getObject("absolute_expires_at", OffsetDateTime.class),
            rs.getObject("revoked_at", OffsetDateTime.class));

    private final JdbcClient jdbc;
    private final AppProperties props;
    private final AppLogger log;

    public DeviceService(JdbcClient jdbc, AppProperties props, AppLogger log) {
        this.jdbc = jdbc;
        this.props = props;
        this.log = log;
    }

    private static OffsetDateTime now() {
        return OffsetDateTime.now(ZoneOffset.UTC);
    }

    private static ApiError revoked() {
        return ApiError.unauthorized("session_revoked", "Session revoked. Please sign in again.");
    }

    @Transactional
    public Issued issue(long userId, int authVersion, boolean remember, ClientInfo ci) {
        String selector = Hashes.randomToken(12);
        String validator = Hashes.randomToken(32);
        OffsetDateTime now = now();
        OffsetDateTime exp = remember ? now.plusDays(props.rememberDays()) : now.plusHours(props.sessionHours());
        OffsetDateTime abs = now.plusDays(props.rememberMaxDays());
        if (exp.isAfter(abs)) exp = abs;

        long id = jdbc.sql("""
                INSERT INTO auth_devices (user_id, selector, validator_hash, browser, os, ip, label, remember,
                                          auth_version, rotated_at, last_used_at, expires_at, absolute_expires_at)
                VALUES (:uid, :sel, :vh, :browser, :os, :ip, :label, :remember, :av, :now, :now, :exp, :abs)
                RETURNING id""")
                .param("uid", userId).param("sel", selector).param("vh", Hashes.sha256Hex(validator))
                .param("browser", ci.browser()).param("os", ci.os()).param("ip", ci.ip())
                .param("label", ci.browser() + " on " + ci.os()).param("remember", remember)
                .param("av", authVersion).param("now", now).param("exp", exp).param("abs", abs)
                .query(Long.class).single();

        // keep at most MAX_DEVICES per user: oldest are evicted
        jdbc.sql("""
                DELETE FROM auth_devices WHERE user_id = :uid AND id NOT IN (
                  SELECT id FROM auth_devices WHERE user_id = :uid ORDER BY created_at DESC, id DESC LIMIT :max)""")
                .param("uid", userId).param("max", MAX_DEVICES).update();

        return new Issued(id, selector + "." + validator, remember ? Duration.ofDays(props.rememberDays()) : null);
    }

    /**
     * Validates the refresh cookie and rotates the validator when due. Re-using a rotated-out validator after
     * the grace window revokes the device (theft detection). noRollbackFor: the revocation must be committed.
     */
    @Transactional(noRollbackFor = ApiError.class)
    public RefreshResult refresh(String cookie, ClientInfo ci) {
        int dot = cookie == null ? -1 : cookie.indexOf('.');
        if (dot < 1) throw ApiError.unauthorized("unauthenticated", "Not signed in.");
        String selector = cookie.substring(0, dot);
        String validator = cookie.substring(dot + 1);

        DeviceRow d = jdbc.sql(SELECT + " WHERE d.selector = :s FOR UPDATE OF d").param("s", selector)
                .query(MAPPER).optional()
                .orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));

        OffsetDateTime now = now();
        if (d.revokedAt() != null) throw revoked();
        if (now.isAfter(d.expiresAt()) || now.isAfter(d.absoluteExpiresAt())) {
            throw ApiError.unauthorized("session_expired", "Session expired. Please sign in again.");
        }
        if (!d.browser().equals(ci.browser()) || !d.os().equals(ci.os())
                || (props.rememberBindIp() && !sameNetwork(d.ip(), ci.ip()))) {
            revoke(d.id());
            log.warn("Refresh rejected: client fingerprint changed", Map.of("device", d.id(), "user", d.userId(), "ip", ci.ip()));
            throw revoked();
        }
        if (d.authVersion() != d.userAuthVersion()) throw revoked();

        String h = Hashes.sha256Hex(validator);
        if (Hashes.constantTimeEquals(h, d.validatorHash())) {
            if (now.isAfter(d.rotatedAt().plusMinutes(props.rememberRotateMinutes()))) {
                String nv = Hashes.randomToken(32);
                OffsetDateTime abs = d.absoluteExpiresAt();
                OffsetDateTime exp = d.remember() ? now.plusDays(props.rememberDays()) : now.plusHours(props.sessionHours());
                if (exp.isAfter(abs)) exp = abs;
                jdbc.sql("""
                        UPDATE auth_devices SET validator_hash = :nh, prev_hash = :old, prev_valid_until = :pvu,
                               rotated_at = :now, last_used_at = :now, expires_at = :exp, ip = :ip
                        WHERE id = :id""")
                        .param("nh", Hashes.sha256Hex(nv)).param("old", d.validatorHash())
                        .param("pvu", now.plusSeconds(props.rememberGraceSeconds())).param("now", now)
                        .param("exp", exp).param("ip", ci.ip()).param("id", d.id()).update();
                Duration maxAge = d.remember() ? Duration.between(now, exp) : null;
                return new RefreshResult(d.userId(), d.id(), d.authVersion(), selector + "." + nv, maxAge);
            }
            touch(d.id());
            return new RefreshResult(d.userId(), d.id(), d.authVersion(), null, null);
        }

        if (d.prevHash() != null && Hashes.constantTimeEquals(h, d.prevHash())) {
            if (d.prevValidUntil() != null && now.isBefore(d.prevValidUntil())) {
                touch(d.id());   // parallel tab inside the grace window: valid, cookie jar already has the new value
                return new RefreshResult(d.userId(), d.id(), d.authVersion(), null, null);
            }
            revoke(d.id());
            log.warn("Refresh token reuse detected: device revoked", Map.of("device", d.id(), "user", d.userId(), "ip", ci.ip()));
            throw revoked();
        }
        throw ApiError.unauthorized("unauthenticated", "Not signed in.");
    }

    public Optional<DeviceRow> findForAuth(long deviceId) {
        return jdbc.sql(SELECT + " WHERE d.id = :id").param("id", deviceId).query(MAPPER).optional();
    }

    public void touch(long deviceId) {
        jdbc.sql("UPDATE auth_devices SET last_used_at = now() WHERE id = :id AND last_used_at < now() - interval '1 minute'")
                .param("id", deviceId).update();
    }

    public void revoke(long deviceId) {
        jdbc.sql("UPDATE auth_devices SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL")
                .param("id", deviceId).update();
    }

    public void revokeBySelector(String refreshCookie) {
        if (refreshCookie == null || refreshCookie.indexOf('.') < 1) return;
        jdbc.sql("UPDATE auth_devices SET revoked_at = now() WHERE selector = :s AND revoked_at IS NULL")
                .param("s", refreshCookie.substring(0, refreshCookie.indexOf('.'))).update();
    }

    /** Owner-checked revoke for DELETE /profile/devices/{id}. */
    public boolean revokeOwned(long userId, long deviceId) {
        return jdbc.sql("UPDATE auth_devices SET revoked_at = now() WHERE id = :id AND user_id = :u AND revoked_at IS NULL")
                .param("id", deviceId).param("u", userId).update() == 1;
    }

    public int revokeOthers(long userId, long keepDeviceId) {
        return jdbc.sql("UPDATE auth_devices SET revoked_at = now() WHERE user_id = :u AND id <> :keep AND revoked_at IS NULL")
                .param("u", userId).param("keep", keepDeviceId).update();
    }

    /** After an auth_version bump, the current device adopts the new version. */
    public void restamp(long deviceId, int authVersion) {
        jdbc.sql("UPDATE auth_devices SET auth_version = :av WHERE id = :id").param("av", authVersion).param("id", deviceId).update();
    }

    public List<Map<String, Object>> list(long userId) {
        return jdbc.sql("""
                SELECT id, browser, os, ip, label, remember, last_used_at, created_at, expires_at
                FROM auth_devices WHERE user_id = :u AND revoked_at IS NULL AND expires_at > now()
                ORDER BY last_used_at DESC""").param("u", userId).query().listOfRows();
    }

    static boolean sameNetwork(String a, String b) {
        try {
            byte[] x = InetAddress.getByName(a).getAddress();
            byte[] y = InetAddress.getByName(b).getAddress();
            if (x.length != y.length) return false;
            int n = x.length == 4 ? 3 : 6;           // /24 for IPv4, /48 for IPv6
            return Arrays.equals(Arrays.copyOf(x, n), Arrays.copyOf(y, n));
        } catch (UnknownHostException | RuntimeException e) {
            return false;
        }
    }
}
