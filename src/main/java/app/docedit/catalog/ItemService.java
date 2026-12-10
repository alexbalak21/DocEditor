package app.docedit.catalog;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.Json;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Items are not personal data: stored in clear, searched in SQL. */
@Service
public class ItemService {

    private static final Map<String, String> SORTS = Map.of(
            "reference", "reference", "title", "title", "unit", "unit", "price", "price", "created_at", "created_at");
    private static final String COLS = "id, reference, title, unit, price, description, created_at, updated_at";

    private final JdbcClient jdbc;

    public ItemService(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public Map<String, Object> list(Map<String, String> q) {
        int page = Math.max(1, parseInt(q.get("page"), 1));
        int perPage = Math.min(500, Math.max(1, parseInt(q.get("per_page"), 50)));
        String order = SORTS.getOrDefault(q.get("sort"), "title");
        boolean desc = "desc".equalsIgnoreCase(q.getOrDefault("dir", q.getOrDefault("order", "asc")));
        String needle = q.getOrDefault("q", "").trim();

        Map<String, Object> p = new HashMap<>();
        String where = "";
        if (!needle.isEmpty()) {
            where = " WHERE reference ILIKE :q OR title ILIKE :q OR description ILIKE :q";
            p.put("q", "%" + needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%");
        }
        long total = jdbc.sql("SELECT count(*) FROM items" + where).params(p).query(Long.class).single();
        List<Map<String, Object>> rows = jdbc.sql("SELECT " + COLS + " FROM items" + where + " ORDER BY " + order
                        + (desc ? " DESC" : " ASC") + ", id ASC LIMIT :limit OFFSET :offset")
                .params(p).param("limit", perPage).param("offset", (page - 1) * perPage).query().listOfRows();
        return Api.ok("items", rows, "total", total, "page", page, "per_page", perPage);
    }

    public Map<String, Object> get(long id) {
        return Api.ok("item", row(id));
    }

    @Transactional
    public Map<String, Object> create(JsonNode body) {
        long id = jdbc.sql("""
                INSERT INTO items(reference, title, unit, price, description)
                VALUES (:reference, :title, :unit, :price, :description) RETURNING id""")
                .params(fields(body)).query(Long.class).single();
        return Api.ok("item", row(id));
    }

    @Transactional
    public Map<String, Object> update(long id, JsonNode body) {
        row(id);
        jdbc.sql("""
                UPDATE items SET reference = :reference, title = :title, unit = :unit, price = :price,
                       description = :description, updated_at = now() WHERE id = :id""")
                .params(fields(body)).param("id", id).update();
        return Api.ok("item", row(id));
    }

    @Transactional
    public void delete(long id) {
        if (jdbc.sql("DELETE FROM items WHERE id = :id").param("id", id).update() != 1) {
            throw ApiError.notFound("Item not found.");
        }
    }

    private Map<String, Object> row(long id) {
        return jdbc.sql("SELECT " + COLS + " FROM items WHERE id = :id").param("id", id)
                .query().listOfRows().stream().findFirst()
                .orElseThrow(() -> ApiError.notFound("Item not found."));
    }

    private Map<String, Object> fields(JsonNode b) {
        String title = Json.text(b, "title");
        if (title.isEmpty()) throw ApiError.unprocessable("validation", "Item title is required.");
        BigDecimal price = Json.decimal(b, "price", BigDecimal.ZERO).setScale(2, RoundingMode.HALF_UP);
        if (price.signum() < 0 || price.compareTo(new BigDecimal("9999999999.99")) > 0) {
            throw ApiError.unprocessable("validation", "Price is out of range.");
        }
        Map<String, Object> p = new HashMap<>();
        p.put("reference", Json.text(b, "reference"));
        p.put("title", title);
        p.put("unit", Json.text(b, "unit"));
        p.put("price", price);
        p.put("description", Json.text(b, "description"));
        return p;
    }

    private static int parseInt(String s, int def) {
        try {
            return s == null ? def : Integer.parseInt(s.trim());
        } catch (NumberFormatException e) {
            return def;
        }
    }
}
