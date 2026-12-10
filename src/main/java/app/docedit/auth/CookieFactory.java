package app.docedit.auth;

import java.time.Duration;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import app.docedit.config.AppProperties;
import app.docedit.crypto.Hashes;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.stereotype.Component;

@Component
public class CookieFactory {

    public static final String ACCESS = "de_access";
    public static final String REFRESH = "de_refresh";
    public static final String CSRF = "de_csrf";
    public static final String PENDING_2FA = "de_2fa";

    static final String PATH_ACCESS = "/api";
    static final String PATH_AUTH = "/api/v1/auth";

    private final AppProperties props;

    public CookieFactory(AppProperties props) {
        this.props = props;
    }

    private ResponseCookie.ResponseCookieBuilder base(String name, String value, String path, boolean httpOnly) {
        return ResponseCookie.from(name, value).httpOnly(httpOnly).secure(props.secureCookies()).sameSite("Lax").path(path);
    }

    private void add(HttpServletResponse res, ResponseCookie c) {
        res.addHeader(HttpHeaders.SET_COOKIE, c.toString());
    }

    public void access(HttpServletResponse res, String jwt) {
        add(res, base(ACCESS, jwt, PATH_ACCESS, true).build());                 // session cookie
    }

    /** maxAge == null -> session cookie (no "remember me"). */
    public void refresh(HttpServletResponse res, String value, Duration maxAge) {
        ResponseCookie.ResponseCookieBuilder b = base(REFRESH, value, PATH_AUTH, true);
        if (maxAge != null) b.maxAge(maxAge);
        add(res, b.build());
    }

    public void csrf(HttpServletResponse res, String token) {
        add(res, base(CSRF, token, "/", false).build());                        // readable by JS (double-submit)
    }

    public void pending2fa(HttpServletResponse res, String jwt) {
        add(res, base(PENDING_2FA, jwt, PATH_AUTH, true).maxAge(Duration.ofMinutes(5)).build());
    }

    public void clearPending2fa(HttpServletResponse res) {
        add(res, base(PENDING_2FA, "", PATH_AUTH, true).maxAge(0).build());
    }

    public void clearAuth(HttpServletResponse res) {
        add(res, base(ACCESS, "", PATH_ACCESS, true).maxAge(0).build());
        add(res, base(REFRESH, "", PATH_AUTH, true).maxAge(0).build());
        clearPending2fa(res);
    }

    /** Full cookie set after login / 2FA success. */
    public void startSession(HttpServletResponse res, String accessJwt, DeviceService.Issued d) {
        access(res, accessJwt);
        refresh(res, d.refreshValue(), d.cookieMaxAge());
        csrf(res, Hashes.randomToken(24));
        clearPending2fa(res);
    }

    public void ensureCsrf(HttpServletRequest req, HttpServletResponse res) {
        if (value(req, CSRF) == null) csrf(res, Hashes.randomToken(24));
    }

    public static String value(HttpServletRequest req, String name) {
        if (req.getCookies() == null) return null;
        for (jakarta.servlet.http.Cookie c : req.getCookies()) {
            if (c.getName().equals(name) && c.getValue() != null && !c.getValue().isEmpty()) return c.getValue();
        }
        return null;
    }
}
