package app.docedit.auth;

import java.io.IOException;
import java.util.Set;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import app.docedit.common.ApiError;
import app.docedit.common.ApiErrorWriter;
import app.docedit.crypto.Hashes;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/** Double-submit CSRF: X-CSRF-Token header must equal the de_csrf cookie on every unsafe API request. */
@Component
@Order(10)
public class CsrfFilter extends OncePerRequestFilter {

    private static final Set<String> SAFE = Set.of("GET", "HEAD", "OPTIONS");

    private final ApiErrorWriter writer;

    public CsrfFilter(ApiErrorWriter writer) {
        this.writer = writer;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest req) {
        return !req.getRequestURI().startsWith("/api/") || SAFE.contains(req.getMethod());
    }

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String cookie = CookieFactory.value(req, CookieFactory.CSRF);
        String header = req.getHeader("X-CSRF-Token");
        if (cookie == null || header == null || !Hashes.constantTimeEquals(cookie, header)) {
            writer.write(res, ApiError.forbidden("csrf", "Missing or invalid CSRF token."));
            return;
        }
        chain.doFilter(req, res);
    }
}
