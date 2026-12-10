package app.docedit.auth;

/** Authenticated caller, stored as request attribute "auth" by CookieAuthFilter. */
public record AuthContext(long userId, long deviceId) {
    public static final String ATTR = "auth";
}
