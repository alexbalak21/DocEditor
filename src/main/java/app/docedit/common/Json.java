package app.docedit.common;

import java.math.BigDecimal;

import com.fasterxml.jackson.databind.JsonNode;

public final class Json {
    private Json() {}

    public static String text(JsonNode n, String key) {
        JsonNode v = n == null ? null : n.get(key);
        return v == null || v.isNull() ? "" : v.asText("").trim();
    }

    public static boolean bool(JsonNode n, String key) {
        JsonNode v = n == null ? null : n.get(key);
        return v != null && !v.isNull() && v.asBoolean(false);
    }

    public static BigDecimal decimal(JsonNode n, String key, BigDecimal def) {
        JsonNode v = n == null ? null : n.get(key);
        if (v == null || v.isNull() || (v.isTextual() && v.asText().isBlank())) return def;
        try {
            return v.isNumber() ? v.decimalValue() : new BigDecimal(v.asText().trim().replace(',', '.'));
        } catch (NumberFormatException e) {
            throw ApiError.unprocessable("invalid_number", key + " must be a number.");
        }
    }
}
