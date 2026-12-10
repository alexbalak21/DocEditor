package app.docedit.auth;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;

import app.docedit.common.ApiError;

/** DB-backed rate limits (15-minute window). Counters survive restarts and work across instances. */
@Service
public class ThrottleService {

    private static final int LOGIN_PER_EMAIL_IP = 5;
    private static final int LOGIN_PER_IP = 20;
    private static final int TOTP_PER_USER = 10;
    private static final int TOTP_PER_IP = 20;

    private final JdbcClient jdbc;

    public ThrottleService(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public void checkLogin(String email, String ip) {
        String w1 = "success = false AND email = :e AND ip = :ip AND created_at > now() - interval '15 minutes'";
        String w2 = "success = false AND ip = :ip AND created_at > now() - interval '15 minutes'";
        if (count("login_attempts", w1, email, null, ip) >= LOGIN_PER_EMAIL_IP) {
            throw ApiError.throttled(retryAfter("login_attempts", w1, email, null, ip));
        }
        if (count("login_attempts", w2, null, null, ip) >= LOGIN_PER_IP) {
            throw ApiError.throttled(retryAfter("login_attempts", w2, null, null, ip));
        }
    }

    public void recordLogin(String email, String ip, boolean success) {
        jdbc.sql("INSERT INTO login_attempts(email, ip, success) VALUES (:e, :ip, :s)")
                .param("e", email).param("ip", ip).param("s", success).update();
    }

    public void checkTotp(long userId, String ip) {
        String w1 = "user_id = :u AND created_at > now() - interval '15 minutes'";
        String w2 = "ip = :ip AND created_at > now() - interval '15 minutes'";
        if (count("totp_failures", w1, null, userId, null) >= TOTP_PER_USER) {
            throw ApiError.throttled(retryAfter("totp_failures", w1, null, userId, null));
        }
        if (count("totp_failures", w2, null, null, ip) >= TOTP_PER_IP) {
            throw ApiError.throttled(retryAfter("totp_failures", w2, null, null, ip));
        }
    }

    public void recordTotpFailure(long userId, String ip) {
        jdbc.sql("INSERT INTO totp_failures(user_id, ip) VALUES (:u, :ip)").param("u", userId).param("ip", ip).update();
    }

    private long count(String table, String where, String email, Long userId, String ip) {
        return bind(jdbc.sql("SELECT count(*) FROM " + table + " WHERE " + where), where, email, userId, ip)
                .query(Long.class).single();
    }

    private long retryAfter(String table, String where, String email, Long userId, String ip) {
        Long s = bind(jdbc.sql("SELECT COALESCE(CEIL(EXTRACT(EPOCH FROM (MIN(created_at) + interval '15 minutes' - now()))), 900) FROM "
                + table + " WHERE " + where), where, email, userId, ip).query(Long.class).single();
        return Math.max(1, s == null ? 900 : s);
    }

    private JdbcClient.StatementSpec bind(JdbcClient.StatementSpec s, String where, String email, Long userId, String ip) {
        if (where.contains(":e")) s = s.param("e", email);
        if (where.contains(":u")) s = s.param("u", userId);
        if (where.contains(":ip")) s = s.param("ip", ip);
        return s;
    }
}
