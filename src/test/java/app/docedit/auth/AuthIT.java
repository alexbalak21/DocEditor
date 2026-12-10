package app.docedit.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import app.docedit.PostgresIT;
import app.docedit.user.UserRepository;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

class AuthIT extends PostgresIT {

    static final String CSRF = "csrf-token-for-tests";
    static final String UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36";
    static final String EMAIL = "me@example.com";
    static final String PASSWORD = "correct horse battery";

    @Autowired MockMvc mvc;
    @Autowired UserRepository users;
    @Autowired JdbcClient jdbc;
    final BCryptPasswordEncoder enc = new BCryptPasswordEncoder(4);

    @BeforeEach
    void reset() {
        jdbc.sql("TRUNCATE users, login_attempts RESTART IDENTITY CASCADE").update();
        users.create("Test User", EMAIL, enc.encode(PASSWORD));
    }

    private MockHttpServletRequestBuilder jsonPost(String url, String body) {
        return post(url).contentType(MediaType.APPLICATION_JSON).content(body)
                .header("User-Agent", UA).header("X-CSRF-Token", CSRF).cookie(new Cookie("de_csrf", CSRF));
    }

    private MvcResult login(String password) throws Exception {
        return mvc.perform(jsonPost("/api/v1/auth/login",
                "{\"email\":\"" + EMAIL + "\",\"password\":\"" + password + "\",\"remember\":true}")).andReturn();
    }

    @Test
    void postWithoutCsrfIsRejected() throws Exception {
        mvc.perform(post("/api/v1/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"" + EMAIL + "\",\"password\":\"x\"}"))
                .andExpect(status().isForbidden()).andExpect(jsonPath("$.code").value("csrf"));
    }

    @Test
    void loginSetsCookiesAndGrantsAccess() throws Exception {
        MvcResult r = login(PASSWORD);
        assertThat(r.getResponse().getStatus()).isEqualTo(200);
        Cookie access = r.getResponse().getCookie("de_access");
        Cookie refresh = r.getResponse().getCookie("de_refresh");
        assertThat(access).isNotNull();
        assertThat(access.isHttpOnly()).isTrue();
        assertThat(refresh).isNotNull();
        assertThat(refresh.getMaxAge()).isPositive();                       // "remember": persistent

        mvc.perform(get("/api/v1/profile").cookie(access).header("User-Agent", UA))
                .andExpect(status().isOk()).andExpect(jsonPath("$.user.email").value(EMAIL));
        mvc.perform(get("/api/v1/profile")).andExpect(status().isUnauthorized());
    }

    @Test
    void phpBcryptY2HashCanLogIn() throws Exception {
        jdbc.sql("UPDATE users SET password_hash = :h").param("h", enc.encode(PASSWORD).replaceFirst("^\\$2a\\$", "\\$2y\\$")).update();
        assertThat(login(PASSWORD).getResponse().getStatus()).isEqualTo(200);
    }

    @Test
    void wrongPasswordThenThrottled() throws Exception {
        for (int i = 0; i < 5; i++) assertThat(login("nope-nope-nope").getResponse().getStatus()).isEqualTo(401);
        mvc.perform(jsonPost("/api/v1/auth/login", "{\"email\":\"" + EMAIL + "\",\"password\":\"" + PASSWORD + "\"}"))
                .andExpect(status().isTooManyRequests())
                .andExpect(header().exists("Retry-After"))
                .andExpect(jsonPath("$.code").value("throttled"));
    }

    @Test
    void refreshRotatesAndReuseAfterGraceRevokesDevice() throws Exception {
        String v1 = login(PASSWORD).getResponse().getCookie("de_refresh").getValue();

        // make rotation due, then refresh with v1 -> new validator v2
        jdbc.sql("UPDATE auth_devices SET rotated_at = now() - interval '2 hours'").update();
        MvcResult r2 = mvc.perform(jsonPost("/api/v1/auth/refresh", "{}").cookie(new Cookie("de_refresh", v1)))
                .andExpect(status().isOk()).andReturn();
        String v2 = r2.getResponse().getCookie("de_refresh").getValue();
        assertThat(v2).isNotEqualTo(v1);

        // v1 again inside the grace window: tolerated (parallel tab), no new cookie
        mvc.perform(jsonPost("/api/v1/auth/refresh", "{}").cookie(new Cookie("de_refresh", v1))).andExpect(status().isOk());

        // grace over: reuse of v1 = theft -> 401 session_revoked, and v2 dies with the device
        jdbc.sql("UPDATE auth_devices SET prev_valid_until = now() - interval '1 second'").update();
        mvc.perform(jsonPost("/api/v1/auth/refresh", "{}").cookie(new Cookie("de_refresh", v1)))
                .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.code").value("session_revoked"));
        mvc.perform(jsonPost("/api/v1/auth/refresh", "{}").cookie(new Cookie("de_refresh", v2)))
                .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.code").value("session_revoked"));
    }

    @Test
    void logoutRevokesDevice() throws Exception {
        MvcResult l = login(PASSWORD);
        String refresh = l.getResponse().getCookie("de_refresh").getValue();
        mvc.perform(jsonPost("/api/v1/auth/logout", "{}").cookie(new Cookie("de_refresh", refresh))).andExpect(status().isOk());
        mvc.perform(get("/api/v1/profile").cookie(l.getResponse().getCookie("de_access")).header("User-Agent", UA))
                .andExpect(status().isUnauthorized());
    }
}
