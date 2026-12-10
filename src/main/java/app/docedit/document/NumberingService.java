package app.docedit.document;

import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Map;

import app.docedit.config.AppProperties;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * PREFIX-YYYYMMDD-N with one atomic counter per (type, day).
 * TODO(phase 4): read prefixes from the template manifests instead of this table.
 */
@Service
public class NumberingService {

    public static final Map<String, String> PREFIXES = Map.of(
            "invoice", "INV", "quote", "QUO", "proforma", "PRO", "credit-note", "CN", "delivery-note", "DN");

    private final JdbcClient jdbc;
    private final ZoneId zone;

    public NumberingService(JdbcClient jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.zone = ZoneId.of(props.timezone());
    }

    /** Unknown type falls back to the invoice template. */
    public static String normalizeType(String type) {
        return type != null && PREFIXES.containsKey(type) ? type : "invoice";
    }

    public LocalDate today() {
        return LocalDate.now(zone);
    }

    /** Reserves and returns the next number. Joins the caller's transaction (rolls back with it: gapless). */
    @Transactional
    public String next(String type, LocalDate day) {
        String t = normalizeType(type);
        int counter = jdbc.sql("""
                INSERT INTO document_numbers(type, day, counter) VALUES (:t, :d, 1)
                ON CONFLICT (type, day) DO UPDATE SET counter = document_numbers.counter + 1
                RETURNING counter""")
                .param("t", t).param("d", day).query(Integer.class).single();
        return format(t, day, counter);
    }

    /** Preview only: nothing is reserved. */
    public String peek(String type, LocalDate day) {
        String t = normalizeType(type);
        int counter = jdbc.sql("SELECT COALESCE(MAX(counter), 0) + 1 FROM document_numbers WHERE type = :t AND day = :d")
                .param("t", t).param("d", day).query(Integer.class).single();
        return format(t, day, counter);
    }

    private static String format(String type, LocalDate day, int counter) {
        return PREFIXES.get(type) + "-" + day.format(DateTimeFormatter.BASIC_ISO_DATE) + "-" + counter;
    }
}
