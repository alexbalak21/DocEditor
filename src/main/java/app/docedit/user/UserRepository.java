package app.docedit.user;

import java.util.Optional;

import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class UserRepository {

    private static final RowMapper<User> MAPPER = (rs, i) -> new User(
            rs.getLong("id"),
            rs.getString("name"),
            rs.getString("email"),
            rs.getString("password_hash"),
            rs.getInt("auth_version"),
            rs.getString("totp_secret"),
            rs.getString("totp_pending_secret"),
            rs.getBoolean("totp_enabled"),
            (Long) rs.getObject("totp_last_step"));

    private static final String COLS =
            "id, name, email, password_hash, auth_version, totp_secret, totp_pending_secret, totp_enabled, totp_last_step";

    private final JdbcClient jdbc;

    public UserRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<User> findById(long id) {
        return jdbc.sql("SELECT " + COLS + " FROM users WHERE id = :id").param("id", id).query(MAPPER).optional();
    }

    public Optional<User> findByEmail(String email) {
        return jdbc.sql("SELECT " + COLS + " FROM users WHERE email = :e").param("e", email).query(MAPPER).optional();
    }

    public long count() {
        return jdbc.sql("SELECT count(*) FROM users").query(Long.class).single();
    }

    public long create(String name, String email, String passwordHash) {
        return jdbc.sql("INSERT INTO users(name, email, password_hash) VALUES (:n, :e, :p) RETURNING id")
                .param("n", name).param("e", email).param("p", passwordHash)
                .query(Long.class).single();
    }

    public void updateProfile(long id, String name, String email) {
        jdbc.sql("UPDATE users SET name = :n, email = :e WHERE id = :id")
                .param("n", name).param("e", email).param("id", id).update();
    }

    public void setPassword(long id, String hash) {
        jdbc.sql("UPDATE users SET password_hash = :h WHERE id = :id").param("h", hash).param("id", id).update();
    }

    /** Invalidates every session except those re-stamped afterwards. Returns the new version. */
    public int bumpAuthVersion(long id) {
        return jdbc.sql("UPDATE users SET auth_version = auth_version + 1 WHERE id = :id RETURNING auth_version")
                .param("id", id).query(Integer.class).single();
    }

    public void setPendingSecret(long id, String encrypted) {
        jdbc.sql("UPDATE users SET totp_pending_secret = :s WHERE id = :id").param("s", encrypted).param("id", id).update();
    }

    public void enableTotp(long id, long lastStep) {
        jdbc.sql("""
                UPDATE users SET totp_secret = totp_pending_secret, totp_pending_secret = NULL,
                                 totp_enabled = true, totp_last_step = :step
                WHERE id = :id AND totp_pending_secret IS NOT NULL""")
                .param("step", lastStep).param("id", id).update();
    }

    public void disableTotp(long id) {
        jdbc.sql("""
                UPDATE users SET totp_secret = NULL, totp_pending_secret = NULL,
                                 totp_enabled = false, totp_last_step = NULL
                WHERE id = :id""").param("id", id).update();
    }

    /** Atomic replay guard: true only for the first use of a time step newer than the last accepted one. */
    public boolean advanceTotpStep(long id, long step) {
        return jdbc.sql("UPDATE users SET totp_last_step = :s WHERE id = :id AND (totp_last_step IS NULL OR totp_last_step < :s)")
                .param("s", step).param("id", id).update() == 1;
    }
}
