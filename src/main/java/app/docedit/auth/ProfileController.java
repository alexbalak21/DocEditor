package app.docedit.auth;

import java.util.List;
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
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/profile")
public class ProfileController {

    private final AccountService accounts;
    private final DeviceService devices;
    private final UserRepository users;
    private final JwtService jwt;
    private final CookieFactory cookies;
    private final AppProperties props;

    public ProfileController(AccountService accounts, DeviceService devices, UserRepository users, JwtService jwt,
                             CookieFactory cookies, AppProperties props) {
        this.accounts = accounts;
        this.devices = devices;
        this.users = users;
        this.jwt = jwt;
        this.cookies = cookies;
        this.props = props;
    }

    private User me(AuthContext ctx) {
        return users.findById(ctx.userId()).orElseThrow(() -> ApiError.unauthorized("unauthenticated", "Not signed in."));
    }

    /** auth_version changed: the current device's access token must be re-issued. */
    private void reissue(HttpServletResponse res, AuthContext ctx, int av) {
        cookies.access(res, jwt.issueAccess(ctx.userId(), ctx.deviceId(), av));
    }

    @GetMapping
    public Map<String, Object> get(@RequestAttribute(AuthContext.ATTR) AuthContext ctx) {
        return Api.ok("user", accounts.view(me(ctx)));
    }

    @PutMapping
    public Map<String, Object> update(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @RequestBody JsonNode body) {
        accounts.updateProfile(ctx.userId(), Json.text(body, "name"), Json.text(body, "email"));
        return Api.ok("user", accounts.view(me(ctx)));
    }

    @PutMapping("/password")
    public Map<String, Object> password(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @RequestBody JsonNode body,
                                        HttpServletResponse res) {
        int av = accounts.changePassword(ctx.userId(), ctx.deviceId(),
                body.path("current_password").asText(""), body.path("new_password").asText(""));
        reissue(res, ctx, av);
        return Api.ok();
    }

    @GetMapping("/devices")
    public Map<String, Object> listDevices(@RequestAttribute(AuthContext.ATTR) AuthContext ctx) {
        List<Map<String, Object>> rows = devices.list(ctx.userId());
        for (Map<String, Object> r : rows) r.put("current", ((Number) r.get("id")).longValue() == ctx.deviceId());
        return Api.ok("devices", rows);
    }

    @DeleteMapping("/devices/{id}")
    public Map<String, Object> revokeDevice(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @PathVariable long id) {
        if (!devices.revokeOwned(ctx.userId(), id)) throw ApiError.notFound("Device not found.");
        return Api.ok();
    }

    @PostMapping("/devices/revoke-others")
    public Map<String, Object> revokeOthers(@RequestAttribute(AuthContext.ATTR) AuthContext ctx) {
        return Api.ok("revoked", devices.revokeOthers(ctx.userId(), ctx.deviceId()));
    }

    @PostMapping("/2fa/setup")
    public Map<String, Object> setup(@RequestAttribute(AuthContext.ATTR) AuthContext ctx) {
        AccountService.TotpSetup s = accounts.startTotpSetup(ctx.userId());
        return Api.ok("secret", s.secret(), "otpauth_uri", s.otpauthUri());
    }

    @PostMapping("/2fa/enable")
    public Map<String, Object> enable(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @RequestBody JsonNode body,
                                      HttpServletRequest req, HttpServletResponse res) {
        AccountService.EnableResult r = accounts.enableTotp(ctx.userId(), ctx.deviceId(), Json.text(body, "code"),
                ClientInfo.from(req, props.trustedProxy()).ip());
        reissue(res, ctx, r.authVersion());          // the current session survives enabling 2FA
        return Api.ok("recovery_codes", r.recoveryCodes());
    }

    @PostMapping("/2fa/disable")
    public Map<String, Object> disable(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @RequestBody JsonNode body,
                                       HttpServletRequest req, HttpServletResponse res) {
        int av = accounts.disableTotp(ctx.userId(), ctx.deviceId(), body.path("password").asText(""),
                Json.text(body, "code"), ClientInfo.from(req, props.trustedProxy()).ip());
        reissue(res, ctx, av);
        return Api.ok();
    }

    @PostMapping("/2fa/recovery-codes")
    public Map<String, Object> recoveryCodes(@RequestAttribute(AuthContext.ATTR) AuthContext ctx, @RequestBody JsonNode body,
                                             HttpServletRequest req) {
        List<String> codes = accounts.regenerateRecoveryCodes(ctx.userId(), body.path("password").asText(""),
                Json.text(body, "code"), ClientInfo.from(req, props.trustedProxy()).ip());
        return Api.ok("recovery_codes", codes);
    }
}
