package app.docedit.common;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Map;

import app.docedit.config.AppProperties;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;

/** Business log: daily file app-YYYY-MM-DD.log plus the app_logs table. Never throws. */
@Component
public class AppLogger {

    private static final Logger slf4j = LoggerFactory.getLogger(AppLogger.class);
    private static final DateTimeFormatter TS = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("yyyy-MM-dd");

    private final JdbcClient jdbc;
    private final AppProperties props;
    private final ObjectMapper mapper;

    public AppLogger(JdbcClient jdbc, AppProperties props, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.props = props;
        this.mapper = mapper;
    }

    public void info(String message, Map<String, ?> ctx) { write("INFO", message, ctx); }
    public void warn(String message, Map<String, ?> ctx) { write("WARNING", message, ctx); }
    public void error(String message, Map<String, ?> ctx) { write("ERROR", message, ctx); }

    private synchronized void write(String level, String message, Map<String, ?> ctx) {
        try {
            String json = ctx == null || ctx.isEmpty() ? "" : mapper.writeValueAsString(ctx);
            ZonedDateTime now = ZonedDateTime.now(ZoneOffset.UTC);
            String line = "[" + TS.format(now) + "] " + level + " " + message + (json.isEmpty() ? "" : " " + json) + "\n";
            Path dir = Path.of(props.logDir());
            Files.createDirectories(dir);
            Files.writeString(dir.resolve("app-" + DAY.format(now) + ".log"), line, StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            jdbc.sql("INSERT INTO app_logs(level, message, context) VALUES (:l, :m, :c)")
                    .param("l", level).param("m", message).param("c", json).update();
        } catch (IOException | RuntimeException e) {
            slf4j.warn("Could not write business log: {}", e.toString());
        }
    }
}
