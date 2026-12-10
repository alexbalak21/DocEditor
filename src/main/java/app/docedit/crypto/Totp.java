package app.docedit.crypto;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30 s) with RFC 4648 base32 secrets. */
public final class Totp {

    private static final String ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    private static final SecureRandom RANDOM = new SecureRandom();

    private Totp() {}

    public static String generateSecret() {
        byte[] b = new byte[20];
        RANDOM.nextBytes(b);
        return base32Encode(b);
    }

    public static long stepAt(long epochSeconds) {
        return epochSeconds / 30;
    }

    public static String code(String secretBase32, long step) {
        try {
            byte[] msg = new byte[8];
            for (int i = 7, s = 0; i >= 0; i--, s += 8) msg[i] = (byte) (step >>> s);
            Mac mac = Mac.getInstance("HmacSHA1");
            mac.init(new SecretKeySpec(base32Decode(secretBase32), "HmacSHA1"));
            byte[] h = mac.doFinal(msg);
            int off = h[h.length - 1] & 0x0f;
            int bin = ((h[off] & 0x7f) << 24) | ((h[off + 1] & 0xff) << 16) | ((h[off + 2] & 0xff) << 8) | (h[off + 3] & 0xff);
            return String.format("%06d", bin % 1_000_000);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Returns the matching time step within +/- window, or -1. Caller must enforce one-time use. */
    public static long verify(String secretBase32, String code, long nowEpochSeconds, int window) {
        if (code == null || !code.matches("\\d{6}")) return -1;
        long current = stepAt(nowEpochSeconds);
        byte[] given = code.getBytes(StandardCharsets.US_ASCII);
        long match = -1;
        for (long s = current - window; s <= current + window; s++) {
            // no early exit: constant work whatever the outcome
            if (MessageDigest.isEqual(given, code(secretBase32, s).getBytes(StandardCharsets.US_ASCII))) match = s;
        }
        return match;
    }

    public static String uri(String issuer, String account, String secret) {
        String i = enc(issuer);
        return "otpauth://totp/" + i + ":" + enc(account) + "?secret=" + secret + "&issuer=" + i
                + "&algorithm=SHA1&digits=6&period=30";
    }

    private static String enc(String s) {
        return URLEncoder.encode(s, StandardCharsets.UTF_8).replace("+", "%20");
    }

    static String base32Encode(byte[] data) {
        StringBuilder sb = new StringBuilder();
        int buffer = 0, bits = 0;
        for (byte b : data) {
            buffer = (buffer << 8) | (b & 0xff);
            bits += 8;
            while (bits >= 5) {
                sb.append(ALPHABET.charAt((buffer >> (bits - 5)) & 31));
                bits -= 5;
            }
        }
        if (bits > 0) sb.append(ALPHABET.charAt((buffer << (5 - bits)) & 31));
        return sb.toString();
    }

    static byte[] base32Decode(String s) {
        String in = s.replace("=", "").replace(" ", "").toUpperCase();
        byte[] out = new byte[in.length() * 5 / 8];
        int buffer = 0, bits = 0, idx = 0;
        for (char c : in.toCharArray()) {
            int v = ALPHABET.indexOf(c);
            if (v < 0) throw new IllegalArgumentException("Invalid base32 character");
            buffer = (buffer << 5) | v;
            bits += 5;
            if (bits >= 8) {
                out[idx++] = (byte) ((buffer >> (bits - 8)) & 0xff);
                bits -= 8;
            }
        }
        return out;
    }
}
