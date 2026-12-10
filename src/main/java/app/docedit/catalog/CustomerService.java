package app.docedit.catalog;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.Json;
import app.docedit.crypto.Hashes;
import app.docedit.crypto.SecretBox;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Customer columns are encrypted at rest, so search/sort happen in memory after decryption (single user,
 * small catalogue). natural_key is an HMAC blind index (lower(name)|lower(email)) used for dedupe and upsert.
 */
@Service
public class CustomerService {

    static final List<String> FIELDS = List.of("name", "email", "phone", "address", "vat_number", "notes");

    private final JdbcClient jdbc;
    private final SecretBox box;
    private final Hashes hashes;

    public CustomerService(JdbcClient jdbc, SecretBox box, Hashes hashes) {
        this.jdbc = jdbc;
        this.box = box;
        this.hashes = hashes;
    }

    public Map<String, Object> list(Map<String, String> q) {
        String needle = q.getOrDefault("q", "").trim().toLowerCase();
        String sort = FIELDS.contains(q.get("sort")) ? q.get("sort") : "name";
        boolean desc = "desc".equalsIgnoreCase(q.getOrDefault("dir", q.getOrDefault("order", "asc")));
        int page = Math.max(1, parseInt(q.get("page"), 1));
        int perPage = Math.min(500, Math.max(1, parseInt(q.get("per_page"), 50)));

        List<Map<String, Object>> all = new ArrayList<>();
        for (Map<String, Object> row : jdbc.sql("SELECT * FROM customers").query().listOfRows()) {
            Map<String, Object> c = decode(row);
            if (needle.isEmpty() || matches(c, needle)) all.add(c);
        }
        Comparator<Map<String, Object>> cmp = Comparator.comparing(c -> String.valueOf(c.get(sort)).toLowerCase());
        all.sort(desc ? cmp.reversed() : cmp);
        int from = Math.min(all.size(), (page - 1) * perPage);
        int to = Math.min(all.size(), from + perPage);
        return Api.ok("customers", all.subList(from, to), "total", all.size(), "page", page, "per_page", perPage);
    }

    public Map<String, Object> get(long id) {
        return Api.ok("customer", decode(row(id)));
    }

    @Transactional
    public Map<String, Object> create(JsonNode body) {
        Map<String, String> f = validate(body);
        try {
            long id = jdbc.sql("""
                    INSERT INTO customers(natural_key, name, email, phone, address, vat_number, notes)
                    VALUES (:nk, :name, :email, :phone, :address, :vat_number, :notes) RETURNING id""")
                    .params(encryptedParams(f)).param("nk", naturalKey(f)).query(Long.class).single();
            return Api.ok("customer", decode(row(id)));
        } catch (DuplicateKeyException e) {
            throw ApiError.conflict("customer_exists", "A customer with this name and email already exists.", null);
        }
    }

    @Transactional
    public Map<String, Object> update(long id, JsonNode body) {
        row(id);
        Map<String, String> f = validate(body);
        try {
            jdbc.sql("""
                    UPDATE customers SET natural_key = :nk, name = :name, email = :email, phone = :phone,
                           address = :address, vat_number = :vat_number, notes = :notes, updated_at = now()
                    WHERE id = :id""")
                    .params(encryptedParams(f)).param("nk", naturalKey(f)).param("id", id).update();
        } catch (DuplicateKeyException e) {
            throw ApiError.conflict("customer_exists", "A customer with this name and email already exists.", null);
        }
        return Api.ok("customer", decode(row(id)));
    }

    @Transactional
    public void delete(long id) {
        if (jdbc.sql("DELETE FROM customers WHERE id = :id").param("id", id).update() != 1) {
            throw ApiError.notFound("Customer not found.");
        }
    }

    /** Called whenever a document is saved: the customer block becomes / updates a catalogue entry. */
    public void upsertFromDocument(JsonNode customer) {
        Map<String, String> f = new LinkedHashMap<>();
        for (String k : FIELDS) f.put(k, Json.text(customer, k));
        if (f.get("name").isEmpty()) return;
        jdbc.sql("""
                INSERT INTO customers(natural_key, name, email, phone, address, vat_number, notes)
                VALUES (:nk, :name, :email, :phone, :address, :vat_number, :notes)
                ON CONFLICT (natural_key) DO UPDATE SET
                    name = EXCLUDED.name, email = EXCLUDED.email, phone = EXCLUDED.phone, address = EXCLUDED.address,
                    vat_number = EXCLUDED.vat_number, notes = EXCLUDED.notes, updated_at = now()""")
                .params(encryptedParams(f)).param("nk", naturalKey(f)).update();
    }

    // ------------------------------------------------------------------ helpers

    private Map<String, Object> row(long id) {
        Optional<Map<String, Object>> r = jdbc.sql("SELECT * FROM customers WHERE id = :id").param("id", id)
                .query().listOfRows().stream().findFirst();
        return r.orElseThrow(() -> ApiError.notFound("Customer not found."));
    }

    private Map<String, Object> decode(Map<String, Object> row) {
        Map<String, Object> c = new LinkedHashMap<>();
        c.put("id", row.get("id"));
        for (String k : FIELDS) c.put(k, box.decrypt((String) row.get(k)));
        c.put("created_at", row.get("created_at"));
        c.put("updated_at", row.get("updated_at"));
        return c;
    }

    private Map<String, String> validate(JsonNode body) {
        Map<String, String> f = new LinkedHashMap<>();
        for (String k : FIELDS) f.put(k, Json.text(body, k));
        if (f.get("name").isEmpty()) throw ApiError.unprocessable("validation", "Customer name is required.");
        for (Map.Entry<String, String> e : f.entrySet()) {
            if (e.getValue().length() > 2000) throw ApiError.unprocessable("validation", e.getKey() + " is too long.");
        }
        return f;
    }

    private Map<String, Object> encryptedParams(Map<String, String> f) {
        Map<String, Object> p = new LinkedHashMap<>();
        for (String k : FIELDS) p.put(k, box.encrypt(f.get(k)));
        return p;
    }

    private String naturalKey(Map<String, String> f) {
        return hashes.hmacHex(f.get("name").toLowerCase() + "|" + f.get("email").toLowerCase());
    }

    private static boolean matches(Map<String, Object> c, String needle) {
        for (String k : FIELDS) {
            if (!"notes".equals(k) && String.valueOf(c.get(k)).toLowerCase().contains(needle)) return true;
        }
        return false;
    }

    private static int parseInt(String s, int def) {
        try {
            return s == null ? def : Integer.parseInt(s.trim());
        } catch (NumberFormatException e) {
            return def;
        }
    }
}
