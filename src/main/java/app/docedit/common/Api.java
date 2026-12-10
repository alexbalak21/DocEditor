package app.docedit.common;

import java.util.LinkedHashMap;
import java.util.Map;

/** Tiny helpers to build response bodies: Api.ok("user", u, "x", 1) -> {"ok":true,"user":..,"x":1}. */
public final class Api {
    private Api() {}

    public static Map<String, Object> ok(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", true);
        for (int i = 0; i + 1 < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return m;
    }

    public static Map<String, Object> map(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i + 1 < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return m;
    }
}
