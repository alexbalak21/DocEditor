package app.docedit.crypto;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.charset.StandardCharsets;

import org.junit.jupiter.api.Test;

class TotpTest {

    // RFC 6238 appendix B secret "12345678901234567890" (SHA-1), last 6 digits of the published 8-digit codes
    private static final String SECRET = Totp.base32Encode("12345678901234567890".getBytes(StandardCharsets.US_ASCII));

    @Test
    void matchesRfc6238Vectors() {
        assertThat(SECRET).isEqualTo("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ");
        assertThat(Totp.code(SECRET, 59 / 30)).isEqualTo("287082");
        assertThat(Totp.code(SECRET, 1111111109L / 30)).isEqualTo("081804");
        assertThat(Totp.code(SECRET, 1111111111L / 30)).isEqualTo("050471");
        assertThat(Totp.code(SECRET, 2000000000L / 30)).isEqualTo("279037");
    }

    @Test
    void verifyReturnsStepAndHonoursWindow() {
        long now = 1111111109L;
        long step = now / 30;
        assertThat(Totp.verify(SECRET, "081804", now, 1)).isEqualTo(step);
        assertThat(Totp.verify(SECRET, Totp.code(SECRET, step - 1), now, 1)).isEqualTo(step - 1);
        assertThat(Totp.verify(SECRET, Totp.code(SECRET, step + 2), now, 1)).isEqualTo(-1);
        assertThat(Totp.verify(SECRET, "abc123", now, 1)).isEqualTo(-1);
    }

    @Test
    void base32RoundTrips() {
        String s = Totp.generateSecret();
        assertThat(Totp.base32Encode(Totp.base32Decode(s))).isEqualTo(s);
        assertThat(s).hasSize(32);
    }

    @Test
    void otpauthUriIsWellFormed() {
        assertThat(Totp.uri("DocEditor", "me@example.com", SECRET))
                .startsWith("otpauth://totp/DocEditor:me%40example.com?secret=" + SECRET + "&issuer=DocEditor");
    }
}
