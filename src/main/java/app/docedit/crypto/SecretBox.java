package app.docedit.crypto;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;

import app.docedit.config.AppProperties;
import org.bouncycastle.crypto.engines.XSalsa20Engine;
import org.bouncycastle.crypto.generators.Poly1305KeyGenerator;
import org.bouncycastle.crypto.macs.Poly1305;
import org.bouncycastle.crypto.params.KeyParameter;
import org.bouncycastle.crypto.params.ParametersWithIV;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * NaCl/libsodium crypto_secretbox (XSalsa20-Poly1305), byte-compatible with PHP sodium_crypto_secretbox
 * and PyNaCl. Stored form: base64( nonce(24) || mac(16) || ciphertext ).
 * decrypt() passes non-envelope values through unchanged so partially migrated data still loads.
 */
@Component
public class SecretBox {

    private static final int NONCE_LEN = 24;
    private static final int MAC_LEN = 16;

    private final byte[] key;
    private final SecureRandom random = new SecureRandom();

    @Autowired
    public SecretBox(AppProperties props) {
        this(decodeKey(props.key()));
    }

    public SecretBox(byte[] key) {
        if (key == null || key.length != 32) throw new IllegalStateException("APP_KEY must decode to exactly 32 bytes");
        this.key = key.clone();
    }

    public static byte[] decodeKey(String b64) {
        if (b64 == null || b64.isBlank()) {
            throw new IllegalStateException("APP_KEY is not set. Generate one with: java -jar docedit.jar --cmd=generate-key");
        }
        try {
            byte[] k = Base64.getDecoder().decode(b64.trim());
            if (k.length != 32) throw new IllegalStateException("APP_KEY must decode to exactly 32 bytes");
            return k;
        } catch (IllegalArgumentException e) {
            throw new IllegalStateException("APP_KEY is not valid base64");
        }
    }

    public String encrypt(String plaintext) {
        byte[] nonce = new byte[NONCE_LEN];
        random.nextBytes(nonce);
        byte[] msg = plaintext.getBytes(StandardCharsets.UTF_8);

        XSalsa20Engine engine = new XSalsa20Engine();
        engine.init(true, new ParametersWithIV(new KeyParameter(key), nonce));
        byte[] polyKey = new byte[32];
        engine.processBytes(new byte[32], 0, 32, polyKey, 0);       // first 32 keystream bytes = Poly1305 key
        byte[] ct = new byte[msg.length];
        engine.processBytes(msg, 0, msg.length, ct, 0);              // message starts at keystream offset 32
        byte[] mac = mac(polyKey, ct);

        byte[] out = new byte[NONCE_LEN + MAC_LEN + ct.length];
        System.arraycopy(nonce, 0, out, 0, NONCE_LEN);
        System.arraycopy(mac, 0, out, NONCE_LEN, MAC_LEN);
        System.arraycopy(ct, 0, out, NONCE_LEN + MAC_LEN, ct.length);
        return Base64.getEncoder().encodeToString(out);
    }

    public String decrypt(String envelope) {
        if (envelope == null || envelope.isEmpty()) return envelope;
        byte[] raw;
        try {
            raw = Base64.getDecoder().decode(envelope);
        } catch (IllegalArgumentException e) {
            return envelope;                                         // plaintext passthrough
        }
        if (raw.length < NONCE_LEN + MAC_LEN) return envelope;       // too short to be an envelope

        byte[] nonce = new byte[NONCE_LEN];
        byte[] mac = new byte[MAC_LEN];
        byte[] ct = new byte[raw.length - NONCE_LEN - MAC_LEN];
        System.arraycopy(raw, 0, nonce, 0, NONCE_LEN);
        System.arraycopy(raw, NONCE_LEN, mac, 0, MAC_LEN);
        System.arraycopy(raw, NONCE_LEN + MAC_LEN, ct, 0, ct.length);

        XSalsa20Engine engine = new XSalsa20Engine();
        engine.init(false, new ParametersWithIV(new KeyParameter(key), nonce));
        byte[] polyKey = new byte[32];
        engine.processBytes(new byte[32], 0, 32, polyKey, 0);
        if (!MessageDigest.isEqual(mac, mac(polyKey, ct))) {
            throw new IllegalStateException("Decryption failed: wrong APP_KEY or corrupted data");
        }
        byte[] msg = new byte[ct.length];
        engine.processBytes(ct, 0, ct.length, msg, 0);
        return new String(msg, StandardCharsets.UTF_8);
    }

    private static byte[] mac(byte[] polyKey, byte[] ct) {
        byte[] k = polyKey.clone();
        Poly1305KeyGenerator.clamp(k);                               // idempotent if BC clamps internally
        Poly1305 poly = new Poly1305();
        poly.init(new KeyParameter(k));
        poly.update(ct, 0, ct.length);
        byte[] out = new byte[MAC_LEN];
        poly.doFinal(out, 0);
        return out;
    }
}
