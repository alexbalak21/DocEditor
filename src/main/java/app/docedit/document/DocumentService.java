package app.docedit.document;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import app.docedit.catalog.CustomerService;
import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.AppLogger;
import app.docedit.common.Json;
import app.docedit.crypto.SecretBox;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Documents are stored with summary columns in clear (filtering/sorting) and customer + data encrypted as whole
 * JSON strings. "data" stays an opaque JsonNode: the form is manifest-driven, never bound to rigid classes.
 */
@Service
public class DocumentService {

    private record Fields(String type, String number, String status, LocalDate date, BigDecimal total,
                          String currency, JsonNode customer, JsonNode data) {}

    private final DocumentRepository docs;
    private final NumberingService numbering;
    private final CustomerService customers;
    private final SecretBox box;
    private final ObjectMapper mapper;
    private final AppLogger log;

    public DocumentService(DocumentRepository docs, NumberingService numbering, CustomerService customers,
                           SecretBox box, ObjectMapper mapper, AppLogger log) {
        this.docs = docs;
        this.numbering = numbering;
        this.customers = customers;
        this.box = box;
        this.mapper = mapper;
        this.log = log;
    }

    // ------------------------------------------------------------------ queries

    public Map<String, Object> list(Map<String, String> q) {
        int page = Math.max(1, parseInt(q.get("page"), 1));
        int perPage = Math.min(200, Math.max(1, parseInt(q.get("per_page"), 25)));
        String sort = q.getOrDefault("sort", "created_at");
        boolean desc = !"asc".equalsIgnoreCase(q.getOrDefault("dir", q.getOrDefault("order", "desc")));
        DocumentRepository.Filter f = new DocumentRepository.Filter(
                q.getOrDefault("q", ""), q.getOrDefault("type", ""), q.getOrDefault("status", ""),
                date(q.get("date_from"), "date_from"), date(q.get("date_to"), "date_to"),
                sort, desc, perPage, (page - 1) * perPage);
        List<Map<String, Object>> items = docs.list(f).stream().map(r -> summary(r)).toList();
        return Api.ok("documents", items, "total", docs.count(f), "page", page, "per_page", perPage);
    }

    public Map<String, Object> defaults(String type) {
        String t = NumberingService.normalizeType(type);
        LocalDate today = numbering.today();
        Map<String, Object> d = new LinkedHashMap<>();
        d.put("type", t);
        d.put("number", numbering.peek(t, today));
        d.put("status", "draft");
        d.put("date", today.toString());
        d.put("total", BigDecimal.ZERO.setScale(2));
        d.put("currency", "EUR");
        d.put("customer", mapper.createObjectNode());
        d.put("data", mapper.createObjectNode());
        // TODO(phase 4): issuer/bank defaults and template defaults come from the manifest.
        return Api.ok("document", d);
    }

    public Map<String, Object> get(long id) {
        return Api.ok("document", full(require(id)));
    }

    // ------------------------------------------------------------------ commands

    @Transactional
    public Map<String, Object> create(JsonNode body) {
        Fields f = parse(body, true);
        long id = insertOrConflict(f.type(), f.number(), f.status(), f.date(), f.total(), f.currency(),
                f.customer(), f.data(), null);
        customers.upsertFromDocument(f.customer());
        log.info("Document created", Map.of("id", id, "number", f.number(), "type", f.type()));
        return Api.ok("document", full(require(id)));
    }

    @Transactional
    public Map<String, Object> update(long id, JsonNode body) {
        DocRow existing = require(id);
        Fields f = parse(body, false);
        String number = f.number().isEmpty() ? existing.number() : f.number();
        try {
            docs.update(id, f.type(), number, f.status(), f.date(), f.total(), f.currency(),
                    encrypt(f.customer()), encrypt(f.data()));
        } catch (DuplicateKeyException e) {
            throw numberExists(number);
        }
        customers.upsertFromDocument(f.customer());
        return Api.ok("document", full(require(id)));
    }

    @Transactional
    public void delete(long id) {
        if (!docs.delete(id)) throw ApiError.notFound("Document not found.");
        log.info("Document deleted", Map.of("id", id));
    }

    @Transactional
    public Map<String, Object> duplicate(long id) {
        DocRow src = require(id);
        String base = src.number() + "-COPY";
        String number = base;
        for (int i = 2; docs.numberExists(number); i++) number = base + "-" + i;
        long newId = docs.insert(src.type(), number, "draft", numbering.today(), src.total(), src.currency(),
                src.customerEnc(), src.dataEnc(), null);
        log.info("Document duplicated", Map.of("from", id, "id", newId));
        return Api.ok("document", full(require(newId)));
    }

    /** Quote -> invoice. 422 if not a quote; 409 already_converted unless forced. */
    @Transactional
    public Map<String, Object> convert(long id, boolean force) {
        DocRow src = require(id);
        if (!"quote".equals(src.type())) {
            throw ApiError.unprocessable("not_a_quote", "Only quotes can be converted to invoices.");
        }
        List<Map<String, Object>> existing = docs.invoicesConvertedFrom(id);
        if (!existing.isEmpty() && !force) {
            throw ApiError.conflict("already_converted", "This quote was already converted to an invoice.",
                    Map.of("invoices", existing));
        }
        LocalDate today = numbering.today();
        String number = numbering.next("invoice", today);
        long newId = docs.insert("invoice", number, "draft", today, src.total(), src.currency(),
                src.customerEnc(), src.dataEnc(), id);
        log.info("Quote converted", Map.of("quote", id, "invoice", newId));
        return Api.ok("document", full(require(newId)));
    }

    // ------------------------------------------------------------------ helpers

    private long insertOrConflict(String type, String number, String status, LocalDate date, BigDecimal total,
                                  String currency, JsonNode customer, JsonNode data, Long convertedFrom) {
        String n = number.isEmpty() ? numbering.next(type, date) : number;
        try {
            return docs.insert(type, n, status, date, total, currency, encrypt(customer), encrypt(data), convertedFrom);
        } catch (DuplicateKeyException e) {
            throw numberExists(n);
        }
    }

    private static ApiError numberExists(String number) {
        return ApiError.conflict("number_exists", "A document with number " + number + " already exists.",
                Map.of("number", number));
    }

    private DocRow require(long id) {
        return docs.find(id).orElseThrow(() -> ApiError.notFound("Document not found."));
    }

    private Fields parse(JsonNode b, boolean creating) {
        String type = Json.text(b, "type");
        if (type.isEmpty()) type = "invoice";
        if (!NumberingService.PREFIXES.containsKey(type)) {
            throw ApiError.unprocessable("invalid_type", "Unknown document type: " + type);
        }
        String status = Json.text(b, "status");
        if (status.isEmpty()) status = "draft";
        if (status.length() > 40) throw ApiError.unprocessable("validation", "Status is too long.");
        String number = Json.text(b, "number");
        if (number.length() > 80) throw ApiError.unprocessable("validation", "Number is too long.");
        String currency = Json.text(b, "currency").toUpperCase();
        if (currency.isEmpty()) currency = "EUR";
        if (!currency.matches("[A-Z]{3}")) throw ApiError.unprocessable("validation", "Currency must be a 3-letter code.");
        LocalDate date = date(Json.text(b, "date"), "date");
        if (date == null) date = numbering.today();
        BigDecimal total = Json.decimal(b, "total", BigDecimal.ZERO).setScale(2, RoundingMode.HALF_UP);
        if (total.abs().compareTo(new BigDecimal("9999999999.99")) > 0) {
            throw ApiError.unprocessable("validation", "Total is out of range.");
        }
        JsonNode customer = b.has("customer") && b.get("customer").isObject() ? b.get("customer") : mapper.createObjectNode();
        JsonNode data = b.has("data") && b.get("data").isObject() ? b.get("data") : mapper.createObjectNode();
        return new Fields(type, number, status, date, total, currency, customer, data);
    }

    private static LocalDate date(String s, String field) {
        if (s == null || s.isBlank()) return null;
        try {
            return LocalDate.parse(s.trim());
        } catch (DateTimeParseException e) {
            throw ApiError.unprocessable("invalid_date", field + " must be an ISO date (YYYY-MM-DD).");
        }
    }

    private static int parseInt(String s, int def) {
        try {
            return s == null ? def : Integer.parseInt(s.trim());
        } catch (NumberFormatException e) {
            return def;
        }
    }

    private String encrypt(JsonNode node) {
        try {
            return box.encrypt(mapper.writeValueAsString(node));
        } catch (JsonProcessingException e) {
            throw ApiError.unprocessable("validation", "Invalid JSON content.");
        }
    }

    private JsonNode decrypt(String enc) {
        try {
            String plain = box.decrypt(enc);
            return plain == null || plain.isEmpty() ? mapper.createObjectNode() : mapper.readTree(plain);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Stored document JSON is corrupt", e);
        }
    }

    private Map<String, Object> summary(DocRow r) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", r.id());
        m.put("type", r.type());
        m.put("number", r.number());
        m.put("status", r.status());
        m.put("date", r.date().toString());
        m.put("total", r.total());
        m.put("currency", r.currency());
        m.put("converted_from_id", r.convertedFromId());
        m.put("created_at", r.createdAt());
        m.put("updated_at", r.updatedAt());
        return m;
    }

    private Map<String, Object> full(DocRow r) {
        Map<String, Object> m = summary(r);
        m.put("customer", decrypt(r.customerEnc()));
        m.put("data", decrypt(r.dataEnc()));
        return m;
    }
}
