package app.docedit.misc;

import java.util.Map;

import app.docedit.common.Api;
import app.docedit.config.AppProperties;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class HealthController {

    private final JdbcClient jdbc;
    private final AppProperties props;

    public HealthController(JdbcClient jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    @GetMapping("/health")
    public Map<String, Object> health() {
        boolean db;
        try {
            db = jdbc.sql("SELECT 1").query(Integer.class).single() == 1;
        } catch (RuntimeException e) {
            db = false;
        }
        return Api.ok("status", db ? "up" : "degraded", "db", db);
    }

    @GetMapping("/capabilities")
    public Map<String, Object> capabilities() {
        return Api.ok("pdf", props.pdfEnabled());
    }
}
