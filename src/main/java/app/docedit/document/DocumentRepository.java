package app.docedit.document;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class DocumentRepository {

    public record Filter(String q, String type, String status, LocalDate from, LocalDate to,
                         String sort, boolean desc, int limit, int offset) {}

    private static final Map<String, String> SORTS = Map.of(
            "number", "number", "date", "doc_date", "total", "total", "status", "status", "type", "type",
            "created_at", "created_at", "updated_at", "updated_at");

    private static final RowMapper<DocRow> SUMMARY = (rs, i) -> new DocRow(
            rs.getLong("id"), rs.getString("type"), rs.getString("number"), rs.getString("status"),
            rs.getObject("doc_date", LocalDate.class), rs.getBigDecimal("total"), rs.getString("currency"),
            null, null, (Long) rs.getObject("converted_from_id"),
            rs.getObject("created_at", OffsetDateTime.class), rs.getObject("updated_at", OffsetDateTime.class));

    private static final RowMapper<DocRow> FULL = (rs, i) -> new DocRow(
            rs.getLong("id"), rs.getString("type"), rs.getString("number"), rs.getString("status"),
            rs.getObject("doc_date", LocalDate.class), rs.getBigDecimal("total"), rs.getString("currency"),
            rs.getString("customer"), rs.getString("data"), (Long) rs.getObject("converted_from_id"),
            rs.getObject("created_at", OffsetDateTime.class), rs.getObject("updated_at", OffsetDateTime.class));

    private final JdbcClient jdbc;

    public DocumentRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    private static String escapeLike(String s) {
        return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
    }

    private static String where(Filter f, Map<String, Object> p) {
        StringBuilder w = new StringBuilder(" WHERE 1 = 1");
        if (!f.q().isBlank()) { w.append(" AND number ILIKE :q"); p.put("q", "%" + escapeLike(f.q().trim()) + "%"); }
        if (!f.type().isBlank()) { w.append(" AND type = :type"); p.put("type", f.type()); }
        if (!f.status().isBlank()) { w.append(" AND status = :status"); p.put("status", f.status()); }
        if (f.from() != null) { w.append(" AND doc_date >= :from"); p.put("from", f.from()); }
        if (f.to() != null) { w.append(" AND doc_date <= :to"); p.put("to", f.to()); }
        return w.toString();
    }

    public List<DocRow> list(Filter f) {
        Map<String, Object> p = new HashMap<>();
        String w = where(f, p);
        String order = SORTS.getOrDefault(f.sort(), "created_at");
        return jdbc.sql("SELECT id, type, number, status, doc_date, total, currency, converted_from_id, created_at, updated_at"
                        + " FROM documents" + w + " ORDER BY " + order + (f.desc() ? " DESC" : " ASC") + ", id DESC LIMIT :limit OFFSET :offset")
                .params(p).param("limit", f.limit()).param("offset", f.offset()).query(SUMMARY).list();
    }

    public long count(Filter f) {
        Map<String, Object> p = new HashMap<>();
        return jdbc.sql("SELECT count(*) FROM documents" + where(f, p)).params(p).query(Long.class).single();
    }

    public Optional<DocRow> find(long id) {
        return jdbc.sql("SELECT * FROM documents WHERE id = :id").param("id", id).query(FULL).optional();
    }

    public boolean numberExists(String number) {
        return jdbc.sql("SELECT count(*) FROM documents WHERE number = :n").param("n", number).query(Long.class).single() > 0;
    }

    public long insert(String type, String number, String status, LocalDate date, BigDecimal total, String currency,
                       String customerEnc, String dataEnc, Long convertedFromId) {
        return jdbc.sql("""
                INSERT INTO documents(type, number, status, doc_date, total, currency, customer, data, converted_from_id)
                VALUES (:type, :number, :status, :date, :total, :currency, :customer, :data, :conv)
                RETURNING id""")
                .param("type", type).param("number", number).param("status", status).param("date", date)
                .param("total", total).param("currency", currency).param("customer", customerEnc)
                .param("data", dataEnc).param("conv", convertedFromId)
                .query(Long.class).single();
    }

    public boolean update(long id, String type, String number, String status, LocalDate date, BigDecimal total,
                          String currency, String customerEnc, String dataEnc) {
        return jdbc.sql("""
                UPDATE documents SET type = :type, number = :number, status = :status, doc_date = :date, total = :total,
                       currency = :currency, customer = :customer, data = :data, updated_at = now()
                WHERE id = :id""")
                .param("type", type).param("number", number).param("status", status).param("date", date)
                .param("total", total).param("currency", currency).param("customer", customerEnc)
                .param("data", dataEnc).param("id", id).update() == 1;
    }

    public boolean delete(long id) {
        return jdbc.sql("DELETE FROM documents WHERE id = :id").param("id", id).update() == 1;
    }

    public List<Map<String, Object>> invoicesConvertedFrom(long quoteId) {
        return jdbc.sql("SELECT id, number FROM documents WHERE converted_from_id = :id ORDER BY id")
                .param("id", quoteId).query().listOfRows();
    }
}
