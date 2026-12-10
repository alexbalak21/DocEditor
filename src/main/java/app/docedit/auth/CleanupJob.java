package app.docedit.auth;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
public class CleanupJob {

    private final JdbcClient jdbc;

    public CleanupJob(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Scheduled(cron = "0 17 3 * * *")
    public void run() {
        jdbc.sql("DELETE FROM auth_devices WHERE expires_at < now() - interval '1 day' OR revoked_at < now() - interval '30 days'").update();
        jdbc.sql("DELETE FROM login_attempts WHERE created_at < now() - interval '2 days'").update();
        jdbc.sql("DELETE FROM totp_failures WHERE created_at < now() - interval '2 days'").update();
        jdbc.sql("DELETE FROM password_resets WHERE expires_at < now() - interval '1 day'").update();
        jdbc.sql("DELETE FROM password_reset_requests WHERE created_at < now() - interval '2 days'").update();
    }
}
