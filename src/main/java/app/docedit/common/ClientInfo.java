package app.docedit.common;

import jakarta.servlet.http.HttpServletRequest;

/** Who is calling: IP (proxy-aware only when TRUSTED_PROXY=true) and a coarse browser/OS fingerprint. */
public record ClientInfo(String ip, String browser, String os, String userAgent) {

    public static ClientInfo from(HttpServletRequest req, boolean trustProxy) {
        String ip = req.getRemoteAddr();
        if (trustProxy) {
            String xff = req.getHeader("X-Forwarded-For");
            if (xff != null && !xff.isBlank()) ip = xff.split(",")[0].trim();
        }
        String ua = req.getHeader("User-Agent");
        if (ua == null) ua = "";
        return new ClientInfo(ip == null ? "" : ip, browser(ua), os(ua), ua.length() > 300 ? ua.substring(0, 300) : ua);
    }

    static String browser(String ua) {
        if (ua.contains("Edg/") || ua.contains("EdgA/") || ua.contains("EdgiOS/")) return "Edge";
        if (ua.contains("OPR/") || ua.contains("Opera")) return "Opera";
        if (ua.contains("Firefox/") || ua.contains("FxiOS/")) return "Firefox";
        if (ua.contains("Chrome/") || ua.contains("CriOS/")) return "Chrome";
        if (ua.contains("Safari/")) return "Safari";
        return ua.isEmpty() ? "Unknown" : "Other";
    }

    static String os(String ua) {
        if (ua.contains("Android")) return "Android";
        if (ua.contains("iPhone") || ua.contains("iPad") || ua.contains("iPod")) return "iOS";
        if (ua.contains("Windows")) return "Windows";
        if (ua.contains("Mac OS X") || ua.contains("Macintosh")) return "macOS";
        if (ua.contains("CrOS")) return "ChromeOS";
        if (ua.contains("Linux") || ua.contains("X11")) return "Linux";
        return "Unknown";
    }
}
