package app.docedit.crypto;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Base64;

import org.junit.jupiter.api.Test;

class SecretBoxTest {

    // Generated with PyNaCl: SecretBox(key=bytes(range(32))).encrypt(msg, nonce=bytes(range(24)))
    private static final String KEY_B64 = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=";
    private static final String PYNACL_ENVELOPE =
            "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXtKPU4N1yhj+G0+CxBYadeDY8kSOrpYJU1F/KWgH7JeVyR9pMrF4djjWYVuk=";
    private static final String PLAINTEXT = "héllo DocEditor ✓ {\"a\":1}";

    private final SecretBox box = new SecretBox(Base64.getDecoder().decode(KEY_B64));

    @Test
    void decryptsEnvelopeProducedByLibsodium() {
        assertThat(box.decrypt(PYNACL_ENVELOPE)).isEqualTo(PLAINTEXT);
    }

    @Test
    void roundTrips() {
        String env = box.encrypt(PLAINTEXT);
        assertThat(env).isNotEqualTo(PYNACL_ENVELOPE);               // random nonce
        assertThat(box.decrypt(env)).isEqualTo(PLAINTEXT);
        assertThat(box.decrypt(box.encrypt(""))).isEmpty();
    }

    @Test
    void passesPlaintextThrough() {
        assertThat(box.decrypt("{\"legacy\":true}")).isEqualTo("{\"legacy\":true}");
        assertThat(box.decrypt("hello")).isEqualTo("hello");
        assertThat(box.decrypt("")).isEmpty();
    }

    @Test
    void rejectsTamperedAndWrongKey() {
        byte[] raw = Base64.getDecoder().decode(PYNACL_ENVELOPE);
        raw[raw.length - 1] ^= 1;
        String tampered = Base64.getEncoder().encodeToString(raw);
        assertThatThrownBy(() -> box.decrypt(tampered)).isInstanceOf(IllegalStateException.class);

        SecretBox other = new SecretBox(new byte[32]);
        assertThatThrownBy(() -> other.decrypt(PYNACL_ENVELOPE)).isInstanceOf(IllegalStateException.class);
    }
}
