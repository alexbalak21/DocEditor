package app.docedit.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app")
public record AppProperties(
        String env,
        String url,
        String secretKey,
        String key,
        String timezone,
        int accessTtlMinutes,
        int rememberDays,
        int sessionHours,
        int rememberMaxDays,
        int rememberRotateMinutes,
        int rememberGraceSeconds,
        boolean rememberBindIp,
        String cookieSecure,
        boolean trustedProxy,
        boolean pdfEnabled,
        String spaDist,
        String logDir) {

    public boolean isProduction() {
        return "production".equalsIgnoreCase(env);
    }

    /** COOKIE_SECURE=true|false|auto (auto = secure when APP_URL is https). */
    public boolean secureCookies() {
        if ("true".equalsIgnoreCase(cookieSecure)) return true;
        if ("false".equalsIgnoreCase(cookieSecure)) return false;
        return url != null && url.startsWith("https://");
    }
}
