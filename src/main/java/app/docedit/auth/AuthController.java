package app.docedit.auth;

import java.util.Map;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.ClientInfo;
import app.docedit.common.Json;
import app.docedit.config.AppProperties;
import app.docedit.user.User;
import app.docedit.user.UserRepository;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.web.bind.annotation.CookieValue;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final AccountService accounts;
    private final DeviceService devices;
    private final JwtService jwt;
    private final CookieFactory cookies;
    private final UserRepository users;
    private final AppProperties props;

    public AuthController(AccountService accounts, DeviceService devices, JwtService jwt, CookieFactory cookies,
                          UserRepository users, AppProperties props) {
        this.accounts = accounts;
        this.devices = devices;
        this.jwt = jwt;
        this.cookies = cookies;
        this.users = users;
        this.props = props;
    }

    @PostMapping("/login")
    public Map<String, Object> login(@RequestBody JsonNode body, HttpServletRequest req, HttpServletResponse res) {
        String email = Json.text(body, "email");
        String password = body.path("password").asText("");      // never trim passwords
        if (email.isEmpty() || password.isEmpty()) throw ApiError.unprocessable("validation", "Email and password are required.");
        AccountService.LoginResult r = accounts.login(email, password, Json.bool(body, "remember"),
                ClientInfo.from(req, props.trustedProxy()));
        if (r.twoFactor()) {
            cookies.pending2fa(res, r.pendingToken());
            cookies.ensureCsrf(req, res);
            return Api.ok("two_factor", true);
        }
        cookies.startSession(res, r.accessToken(), r.issued());
        return Api.ok("two_factor", false, "user", accounts.view(r.user()));
    }

    @PostMapping("/2fa/verify")
    public Map<String, Object> verifyTwoFactor(@RequestBody JsonNode body,
                                               @CookieValue(name = CookieFactory.PENDING_2FA, required = false) String pending,
                                               HttpServletRequest req, HttpServletResponse res) {
        AccountService.LoginResult r = accounts.verifyTwoFactor(pending, Json.text(body, "code"),
                ClientInfo.from(req, props.trustedProxy()));
        cookies.startSession(res, r.accessToken(), r.issued());
        return Api.ok("user", accounts.view(r.user()));
    }

    @PostMapping("/refresh")
    public Map<String, Object> refresh(@CookieValue(name = CookieFactory.REFRESH, required = false) String refresh,
                                       HttpServletRequest req, HttpServletResponse res) {
        DeviceService.RefreshResult r;
        try {
            r = devices.refresh(refresh, ClientInfo.from(req, props.trustedProxy()));
        } catch (ApiError e) {
            cookies.clearAuth(res);       // dead session: drop cookies so the SPA lands on the login page
            throw e;
        }
        cookies.access(res, jwt.issueAccess(r.userId(), r.deviceId(), r.authVersion()));
        if (r.newRefreshValue() != null) cookies.refresh(res, r.newRefreshValue(), r.cookieMaxAge());
        cookies.ensureCsrf(req, res);
        return Api.ok();
    }

    @PostMapping("/logout")
    public Map<String, Object> logout(@CookieValue(name = CookieFactory.REFRESH, required = false) String refresh,
                                      HttpServletResponse res) {
        devices.revokeBySelector(refresh);
        cookies.clearAuth(res);
        return Api.ok();
    }

    /** Current user, device, capabilities and CSRF token. Public: answers authenticated=false when signed out. */
    @GetMapping("/session")
    public Map<String, Object> session(@CookieValue(name = CookieFactory.REFRESH, required = false) String refresh,
                                       HttpServletRequest req, HttpServletResponse res) {
        cookies.ensureCsrf(req, res);
        AuthContext ctx = (AuthContext) req.getAttribute(AuthContext.ATTR);
        if (ctx == null) {
            // a refresh cookie may still be valid (remember me): tell the SPA to refresh instead of showing login
            if (refresh != null) throw ApiError.unauthorized("token_expired", "Access token expired.");
            return Api.ok("authenticated", false);
        }
        User u = users.findById(ctx.userId()).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
        String csrf = CookieFactory.value(req, CookieFactory.CSRF);
        return Api.ok("authenticated", true, "user", accounts.view(u), "device_id", ctx.deviceId(),
                "capabilities", Api.map("pdf", props.pdfEnabled()), "csrf", csrf);
    }
}
