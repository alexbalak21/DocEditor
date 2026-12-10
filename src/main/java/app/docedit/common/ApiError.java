package app.docedit.common;

import java.util.LinkedHashMap;
import java.util.Map;

/** Business/HTTP error rendered as {"ok":false,"error":...,"code":...,"details":{...}}. */
public class ApiError extends RuntimeException {

    private final int status;
    private final String code;
    private final Map<String, Object> details;

    public ApiError(int status, String code, String message, Map<String, Object> details) {
        super(message, null, false, false);   // no stack trace: these are control flow
        this.status = status;
        this.code = code;
        this.details = details == null ? Map.of() : details;
    }

    public int getStatus() { return status; }
    public String getCode() { return code; }
    public Map<String, Object> getDetails() { return details; }

    public Map<String, Object> body() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", false);
        m.put("error", getMessage());
        m.put("code", code);
        m.put("details", details);
        return m;
    }

    public static ApiError badRequest(String code, String msg) { return new ApiError(400, code, msg, null); }
    public static ApiError unauthorized(String code, String msg) { return new ApiError(401, code, msg, null); }
    public static ApiError forbidden(String code, String msg) { return new ApiError(403, code, msg, null); }
    public static ApiError notFound(String msg) { return new ApiError(404, "not_found", msg, null); }
    public static ApiError conflict(String code, String msg, Map<String, Object> details) { return new ApiError(409, code, msg, details); }
    public static ApiError unprocessable(String code, String msg) { return new ApiError(422, code, msg, null); }
    public static ApiError unprocessable(String code, String msg, Map<String, Object> details) { return new ApiError(422, code, msg, details); }

    public static ApiError throttled(long retryAfterSeconds) {
        return new ApiError(429, "throttled", "Too many attempts. Try again later.",
                Map.of("retry_after", retryAfterSeconds));
    }
}
