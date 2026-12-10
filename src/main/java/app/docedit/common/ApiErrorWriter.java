package app.docedit.common;

import java.io.IOException;

import jakarta.servlet.http.HttpServletResponse;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

/** Writes an ApiError from inside a servlet filter (where @RestControllerAdvice does not apply). */
@Component
public class ApiErrorWriter {

    private final ObjectMapper mapper;

    public ApiErrorWriter(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    public void write(HttpServletResponse res, ApiError e) throws IOException {
        res.setStatus(e.getStatus());
        if (e.getDetails().get("retry_after") instanceof Number n) {
            res.setHeader("Retry-After", String.valueOf(n.longValue()));
        }
        res.setContentType("application/json");
        res.setCharacterEncoding("UTF-8");
        mapper.writeValue(res.getOutputStream(), e.body());
    }
}
