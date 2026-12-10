package app.docedit.auth;

import java.io.IOException;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.Set;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import app.docedit.common.ApiError;
import app.docedit.common.ApiErrorWriter;
import com.auth0.jwt.exceptions.JWTVerificationException;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Per-request check: JWT -> device row (not revoked/expired, auth_version matches) -> AuthContext attribute.
 * 401 token_expired is returned only for an expired token whose device is still valid (SPA refreshes silently);
 * every other failure is a plain 401 and logs the user out.
 */
@Component
@Order(20)
public class CookieAuthFilter extends OncePerRequestFilter {

    /** Reachable without a session. Auth is still attempted (silently) so controllers can use the context. */
    private static final Set<String> PUBLIC = Set.of(
            "/api/v1/health", "/api/v1/capabilities",
            "/api/v1/auth/login", "/api/v1/auth/2fa/verify", "/api/v1/auth/refresh", "/api/v1/auth/logout",
            "/api/v1/auth/session", "/api/v1/auth/forgot", "/api/v1/auth/reset", "/api/v1/auth/reset/check");

    private final JwtService jwt;
    private final DeviceService devices;
    private final ApiErrorWriter writer;

    public CookieAuthFilter(JwtService jwt, DeviceService devices, ApiErrorWriter writer) {
        this.jwt = jwt;
        this.devices = devices;
        this.writer = writer;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest req) {
        return !req.getRequestURI().startsWith("/api/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        boolean isPublic = PUBLIC.contains(req.getRequestURI());
        try {
            AuthContext ctx = authenticate(CookieFactory.value(req, CookieFactory.ACCESS));
            if (ctx != null) req.setAttribute(AuthContext.ATTR, ctx);
        } catch (ApiError e) {
            if (!isPublic) {
                writer.write(res, e);
                return;
            }
        }
        if (!isPublic && req.getAttribute(AuthContext.ATTR) == null) {
            writer.write(res, ApiError.unauthorized("unauthenticated", "Not signed in."));
            return;
        }
        chain.doFilter(req, res);
    }

    private AuthContext authenticate(String token) {
        if (token == null) return null;
        JwtService.AccessClaims c;
        try {
            c = jwt.verifyAccess(token);
        } catch (JWTVerificationException | NumberFormatException e) {
            throw ApiError.unauthorized("unauthenticated", "Not signed in.");
        }
        Optional<DeviceService.DeviceRow> row = devices.findForAuth(c.deviceId());
        OffsetDateTime now = OffsetDateTime.now(ZoneOffset.UTC);
        if (row.isEmpty()) throw ApiError.unauthorized("session_revoked", "Session revoked.");
        DeviceService.DeviceRow d = row.get();
        if (d.userId() != c.userId() || d.revokedAt() != null || now.isAfter(d.expiresAt())
                || d.authVersion() != c.authVersion() || d.userAuthVersion() != c.authVersion()) {
            throw ApiError.unauthorized("session_revoked", "Session revoked.");
        }
        if (c.expired()) throw ApiError.unauthorized("token_expired", "Access token expired.");
        devices.touch(d.id());
        return new AuthContext(c.userId(), c.deviceId());
    }
}
