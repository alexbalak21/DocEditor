package app.docedit.auth;

import java.util.List;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class RecoveryCodeRepository {

    private final JdbcClient jdbc;

    public RecoveryCodeRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public void replaceAll(long userId, List<String> hmacs) {
        deleteAll(userId);
        for (String h : hmacs) {
            jdbc.sql("INSERT INTO totp_recovery_codes(user_id, code_hmac) VALUES (:u, :h)").param("u", userId).param("h", h).update();
        }
    }

    public void deleteAll(long userId) {
        jdbc.sql("DELETE FROM totp_recovery_codes WHERE user_id = :u").param("u", userId).update();
    }

    /** Single use: true only if an unused matching code was just marked used. */
    public boolean consume(long userId, String hmac) {
        return jdbc.sql("UPDATE totp_recovery_codes SET used_at = now() WHERE user_id = :u AND code_hmac = :h AND used_at IS NULL")
                .param("u", userId).param("h", hmac).update() >= 1;
    }
}
